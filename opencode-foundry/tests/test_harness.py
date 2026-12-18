import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from harness import OpenCode, TurnError


SESSION = "ses_123example"


class HarnessTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.credential = AsyncMock(return_value="test-access-token")
        self.harness = self.make_harness()

    def make_harness(self, timeout=1):
        return OpenCode(self.root, "/unused", "https://example.openai.azure.com/openai/v1",
                        "pilot-model", self.credential, timeout)

    async def test_persistence_and_caller_isolation(self):
        async def invoke(prompt, session, workspace, *_):
            note = workspace / "note.txt"
            if prompt == "write":
                note.write_text("test data", encoding="utf-8")
                return SESSION, "saved"
            return SESSION, note.read_text(encoding="utf-8") if note.exists() else "missing"

        with patch.object(self.harness, "_invoke", side_effect=invoke):
            self.assertEqual(await self.harness.turn("write", "A", "conversation"), "saved")
        resumed = self.make_harness()
        with patch.object(resumed, "_invoke", side_effect=invoke) as cli:
            self.assertEqual(await resumed.turn("read", "A", "conversation"), "test data")
            self.assertEqual(cli.call_args.args[1], SESSION)
            self.assertEqual(await resumed.turn("read", "A", "new-conversation"), "missing")
            self.assertIsNone(cli.call_args.args[1])
            self.assertEqual(await resumed.turn("read", "B", "conversation"), "missing")
            self.assertIsNone(cli.call_args.args[1])
        self.assertEqual(self.credential.await_count, 4)

    async def test_turn_serialization_and_cancellation(self):
        started = asyncio.Event()
        stopped = asyncio.Event()
        cancel = asyncio.Event()

        async def invoke(prompt, session, *_):
            if prompt == "first":
                started.set()
                try:
                    await asyncio.Future()
                finally:
                    stopped.set()
            self.assertTrue(stopped.is_set())
            self.assertIsNone(session)
            return SESSION, "done"

        with patch.object(self.harness, "_invoke", side_effect=invoke) as cli:
            first = asyncio.create_task(self.harness.turn("first", "A", "conversation", cancel))
            await asyncio.wait_for(started.wait(), 1)
            second = asyncio.create_task(self.harness.turn("second", "A", "conversation"))
            await asyncio.sleep(0)
            self.assertEqual(cli.await_count, 1)
            cancel.set()
            with self.assertRaises(asyncio.CancelledError):
                await first
            self.assertEqual(await second, "done")

    async def test_timeout_does_not_save_session(self):
        async def blocked(*_):
            await asyncio.Future()

        harness = self.make_harness(0.05)
        with patch.object(harness, "_invoke", side_effect=blocked):
            with self.assertRaisesRegex(TurnError, "timed out"):
                await harness.turn("test", None, "conversation")
        self.assertEqual(list(self.root.glob("*/session-id")), [])

    async def test_review_rejects_outside_paths_and_symlinks(self):
        with patch.object(self.harness, "_invoke", new_callable=AsyncMock, return_value=(SESSION, "saved")):
            await self.harness.turn("create workspace", "A", "conversation")
        workspace = next(self.root.glob("*/workspace"))
        outside = self.root / "outside.txt"
        outside.write_text("outside", encoding="utf-8")
        (workspace / "link.txt").symlink_to(outside)
        (workspace / "linked-dir").symlink_to(self.root, target_is_directory=True)

        with patch.object(self.harness, "_invoke", new_callable=AsyncMock) as cli:
            for path in ("../outside.txt", str(outside), "link.txt", "linked-dir/outside.txt"):
                with self.subTest(path=path), self.assertRaises(TurnError):
                    await self.harness.turn(f"/review {path}", "A", "conversation")
            cli.assert_not_awaited()

    async def test_events_return_only_final_text_and_surface_model_errors(self):
        def reader(*events):
            stream = asyncio.StreamReader()
            for event in events:
                stream.feed_data((json.dumps({"sessionID": SESSION, **event}) + "\n").encode())
            stream.feed_eof()
            return stream

        stream = reader(
            {"type": "text", "part": {"text": "Let me open the file."}},
            {"type": "tool_use"},
            {"type": "step_start"},
            {"type": "text", "part": {"text": "Final answer."}},
        )
        self.assertEqual(await self.harness._read_events(stream, SESSION), (SESSION, "Final answer."))

        stream = reader({"type": "error", "error": {"message": "sensitive upstream message"}})
        with self.assertRaisesRegex(TurnError, "^OpenCode failed during the model or tool turn\\.$"):
            await self.harness._read_events(stream, SESSION)
