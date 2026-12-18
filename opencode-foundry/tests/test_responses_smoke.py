import asyncio
import json
import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aiohttp import ClientSession, web
from hypercorn.asyncio import serve
from hypercorn.config import Config

from harness import OpenCode
from main import build_app


@unittest.skipUnless(os.environ.get("OPENCODE_TEST_BINARY"), "Set OPENCODE_TEST_BINARY for the CLI smoke test")
class ResponsesSmokeTest(unittest.IsolatedAsyncioTestCase):
    async def test_real_cli_files_and_history(self):
        requests = []

        async def mock_model(request):
            payload = await request.json()
            requests.append((request.headers.get("Authorization"), payload))
            user = [item["content"] for item in payload["input"] if item.get("role") == "user"]
            last_prompt = json.dumps(user[-1])
            if "create note" in last_prompt and not any(
                item.get("type") == "function_call_output" for item in payload["input"]
            ):
                item = {
                    "type": "function_call", "id": "fc_write", "call_id": "call_write",
                    "status": "completed",
                    "name": "write", "arguments": json.dumps({"filePath": "note.txt", "content": "blue sky"}),
                }
            elif not payload.get("tools"):
                text = "reviewed note" if "blue sky" in last_prompt else "summarized page"
                item = {
                    "type": "message", "id": "msg_reader", "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": text, "annotations": []}],
                }
            else:
                text = "saved" if "create note" in last_prompt else "history retained" if len(user) > 1 else "new conversation"
                item = {
                    "type": "message", "id": "msg_reply", "role": "assistant",
                    "status": "completed",
                    "content": [{"type": "output_text", "text": text, "annotations": []}],
                }
            response = {
                "id": "resp_mock", "object": "response", "model": "pilot-model",
                "created_at": 1, "output": [item], "status": "completed",
                "usage": {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2},
            }
            events = [
                {"type": "response.created", "response": {**response, "output": []}},
            ]
            if item["type"] == "message":
                events.extend([
                    {
                        "type": "response.output_item.added", "output_index": 0,
                        "item": {**item, "content": [], "status": "in_progress"},
                    },
                    {
                        "type": "response.output_text.delta", "output_index": 0, "content_index": 0,
                        "item_id": item["id"], "delta": item["content"][0]["text"],
                    },
                ])
            else:
                events.extend([
                    {
                        "type": "response.output_item.added", "output_index": 0,
                        "item": {**item, "arguments": "", "status": "in_progress"},
                    },
                    {
                        "type": "response.function_call_arguments.delta", "output_index": 0,
                        "item_id": item["id"], "delta": item["arguments"],
                    },
                    {
                        "type": "response.function_call_arguments.done", "output_index": 0,
                        "item_id": item["id"], "arguments": item["arguments"], "name": item["name"],
                    },
                ])
            events.extend([
                {"type": "response.output_item.done", "output_index": 0, "item": item},
                {"type": "response.completed", "response": response},
            ])
            body = "".join(
                f"data: {json.dumps({'sequence_number': index, **event})}\n\n"
                for index, event in enumerate(events)
            )
            return web.Response(text=body, content_type="text/event-stream")

        async def token():
            return "mock-token"

        model = web.Application()
        model.router.add_post("/openai/v1/responses", mock_model)
        model_runner = web.AppRunner(model)
        await model_runner.setup()
        self.addAsyncCleanup(model_runner.cleanup)
        model_site = web.TCPSite(model_runner, "127.0.0.1", 0)
        await model_site.start()
        model_addr = model_runner.addresses[0]

        with tempfile.TemporaryDirectory() as scratch, socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            sock.close()
            config = Config()
            config.bind = [f"127.0.0.1:{port}"]
            state = Path(scratch)
            cli = OpenCode(
                state, str(Path(os.environ["OPENCODE_TEST_BINARY"]).resolve()),
                f"http://127.0.0.1:{model_addr[1]}/openai/v1", "pilot-model", token, timeout=30,
            )
            stop = asyncio.Event()
            server = asyncio.create_task(serve(build_app(cli, hosted=False), config, shutdown_trigger=stop.wait))
            try:
                async with asyncio.timeout(5):
                    while True:
                        try:
                            _, writer = await asyncio.open_connection("127.0.0.1", port)
                            writer.close()
                            await writer.wait_closed()
                            break
                        except ConnectionRefusedError:
                            await asyncio.sleep(0.02)
                async with ClientSession(base_url=f"http://127.0.0.1:{port}") as client:
                    async with client.get("/readiness") as result:
                        self.assertEqual(result.status, 200)

                    async def ask(prompt, conversation):
                        async with client.post(
                            "/responses", json={"input": prompt, "conversation": conversation, "store": False}
                        ) as result:
                            reply = await result.json()
                            self.assertEqual(reply.get("status"), "completed", reply)
                            return reply["output"][0]["content"][0]["text"]

                    self.assertEqual(await ask("create note", "conv_a"), "saved")
                    self.assertEqual(next(state.glob("*/workspace/note.txt")).read_text(), "blue sky")
                    reader_start = len(requests)
                    self.assertEqual(await ask("/review note.txt", "conv_a"), "reviewed note")
                    with patch("harness.fetch_public_page", return_value=("https://example.org/", "public sample")) as fetch:
                        self.assertEqual(await ask("/web https://example.org/ 读取并摘要公开网页", "conv_a"),
                                         "summarized page\n\nSource: https://example.org/")
                        fetch.assert_awaited_once_with("https://example.org/")
                    changelog = "https://blog.github.com/changelog/?label=copilot"
                    with patch("harness.fetch_public_page", return_value=(changelog, "Copilot update")) as fetch:
                        self.assertEqual(await ask(f"{changelog}\n列出12月份的更新", "conv_a"),
                                         f"summarized page\n\nSource: {changelog}")
                        fetch.assert_awaited_once_with(changelog)
                    reader_requests = requests[reader_start:]
                    del requests[reader_start:]
                    self.assertEqual(len(reader_requests), 3)
                    for (_, payload), instruction in zip(reader_requests[1:], (
                            "读取并摘要公开网页", "列出12月份的更新"), strict=True):
                        self.assertIn(instruction, json.dumps(payload["input"], ensure_ascii=False))
                    for auth, payload in reader_requests:
                        self.assertEqual(auth, "Bearer mock-token")
                        self.assertFalse(payload.get("tools"))
                        self.assertNotIn("create note", json.dumps(payload["input"]))
                    self.assertEqual(await ask("continue", "conv_a"), "history retained")
                    self.assertEqual(await ask("continue", "conv_b"), "new conversation")
                    self.assertEqual(len(list(state.glob("*/workspace/note.txt"))), 1)
                    for auth, payload in requests:
                        self.assertEqual(auth, "Bearer mock-token")
                        self.assertEqual({tool["name"] for tool in payload["tools"]}, {"edit", "read", "write"})
            finally:
                stop.set()
                await server
