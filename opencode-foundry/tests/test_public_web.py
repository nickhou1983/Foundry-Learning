import socket
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from yarl import URL

from public_web import PublicResolver, WebError, extract_page_text, fetch_public_page, validate_url


class PublicWebTests(unittest.IsolatedAsyncioTestCase):
    def test_url_rejects_cross_boundary_targets(self):
        for address in (
            "http://example.org", "https://localhost", "https://127.0.0.1/",
            "https://[::1]/", "https://[::ffff:127.0.0.1]/", "https://169.254.169.254/",
            "https://127.1/", "https://168.63.129.16/",
            "https://user:password@example.org/", "https://example.org:8443/",
            "https://example.org/?token=example",
            "https://example.org/changelog/?label=copilot",
            "https://github.blog/changelog/?label=copilot&token=example",
            "https://github.blog/changelog/?label=copilot&label=actions",
        ):
            with self.subTest(address=address), self.assertRaises(WebError):
                validate_url(URL(address))
        self.assertEqual(str(validate_url(URL("https://example.org/docs#section"))),
                         "https://example.org/docs")

    def test_changelog_extracts_matching_entries_by_machine_readable_date(self):
        url = validate_url(URL("https://blog.github.com/changelog/?label=copilot"))
        html = """
        <li data-entry data-labels="client-apps copilot">
          <time datetime="2026-12-11">DEC.12</time>
          <a href="/changelog/2026-12-11-copilot-update/"><span>Copilot update</span></a>
          <ul><li><a href="/changelog/?label=copilot">Copilot</a></li></ul>
        </li>
        <li data-entry data-labels="actions">
          <time datetime="2026-12-10">DEC.10</time>
          <a href="/changelog/2026-12-10-actions-update/">Actions update</a>
        </li>
        """
        self.assertEqual(extract_page_text(url, "text/html", html), "2026-12-11 | Copilot update")

    async def test_dns_rejects_mixed_public_and_private_answers(self):
        public = (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", ("8.8.8.8", 443))
        resolver = PublicResolver()
        with patch("public_web.asyncio.get_running_loop") as get_loop:
            get_loop.return_value.getaddrinfo = AsyncMock(return_value=[public])
            self.assertEqual((await resolver.resolve("example.org", 443))[0]["host"], "8.8.8.8")
            for host in ("10.0.0.1", "168.63.129.16"):
                other = (socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", (host, 443))
                get_loop.return_value.getaddrinfo.return_value = [public, other]
                with self.subTest(host=host), self.assertRaisesRegex(WebError, "nonpublic"):
                    await resolver.resolve("example.org", 443)

    async def test_redirect_to_private_target_is_not_requested(self):
        response = MagicMock(status=302, headers={"Location": "https://169.254.169.254/"})
        with patch("public_web.ClientSession") as session:
            client = session.return_value.__aenter__.return_value
            client.get = MagicMock()
            client.get.return_value.__aenter__.return_value = response
            with self.assertRaisesRegex(WebError, "private address"):
                await fetch_public_page("https://example.org/")
            client.get.assert_called_once_with(URL("https://example.org/"), allow_redirects=False)
