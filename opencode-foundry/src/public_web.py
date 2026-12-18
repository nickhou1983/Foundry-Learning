import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser

from aiohttp import ClientError, ClientSession, ClientTimeout, DummyCookieJar, TCPConnector
from aiohttp.abc import AbstractResolver, ResolveResult
from yarl import URL


MAX_PAGE_BYTES = 2 * 1024 * 1024
MAX_PAGE_CHARS = 3000
MAX_CHANGELOG_CHARS = 8000
MAX_REDIRECTS = 3
REDIRECTS = {301, 302, 303, 307, 308}
TEXT_TYPES = {"text/plain", "text/html", "application/xhtml+xml"}
GLOBAL_UNICAST_V6 = ipaddress.IPv6Network("2000::/3")
AZURE_PLATFORM_IP = ipaddress.IPv4Address("168.63.129.16")
CHANGELOG_HOSTS = {"github.blog", "blog.github.com"}
CHANGELOG_PATHS = {"/changelog", "/changelog/"}


class WebError(Exception):
    """A fixed error safe to return to a caller."""


def public_address(value: str) -> bool:
    ip = ipaddress.ip_address(value)
    if isinstance(ip, ipaddress.IPv6Address):
        if ip not in GLOBAL_UNICAST_V6 or ip.sixtofour is not None:
            return False
    elif ip == AZURE_PLATFORM_IP:
        return False
    return ip.is_global and not ip.is_multicast and not ip.is_reserved


def validate_url(url: URL) -> URL:
    try:
        host = url.raw_host
        port = url.port
    except ValueError:
        raise WebError("Provide a valid public HTTPS URL.") from None
    if (
        url.scheme != "https" or not host or port != 443 or url.raw_user is not None
        or url.raw_password is not None or "%" in host
    ):
        raise WebError("Use a public HTTPS URL without credentials or a custom port.")
    if url.raw_query_string and changelog_label(url) is None:
        raise WebError("Query parameters are not supported except the public GitHub Changelog label filter.")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        hostname = host.rstrip(".").lower()
        if (
            "." not in hostname or hostname.replace(".", "").isdigit()
            or hostname.endswith((".localhost", ".local", ".internal", ".home.arpa"))
        ):
            raise WebError("Use a public website, not a local or private address.")
    else:
        if not public_address(host):
            raise WebError("Use a public website, not a local or private address.")
    return url.with_fragment(None)


def changelog_label(url: URL) -> str | None:
    if url.raw_host not in CHANGELOG_HOSTS or url.path not in CHANGELOG_PATHS:
        return None
    items = list(url.query.items())
    if len(items) == 1 and items[0][0] == "label" and re.fullmatch(r"[a-z0-9-]{1,64}", items[0][1]):
        return items[0][1]
    return None


class PublicResolver(AbstractResolver):
    async def resolve(self, host: str, port: int = 0, family: int = socket.AF_UNSPEC) -> list[ResolveResult]:
        addresses = await asyncio.get_running_loop().getaddrinfo(
            host, port, family=family, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP,
        )
        results: list[ResolveResult] = []
        for address_family, _, protocol, _, address in addresses:
            if not public_address(address[0]):
                raise WebError("The website resolved to a nonpublic address.")
            results.append(ResolveResult(hostname=host, host=address[0], port=address[1],
                                         family=address_family, proto=protocol, flags=socket.AI_NUMERICHOST))
        if not results:
            raise WebError("The website has no public address.")
        return results

    async def close(self) -> None:
        pass


class PageText(HTMLParser):
    hidden = {"script", "style", "noscript", "template"}

    def __init__(self):
        super().__init__()
        self.skipped: list[str] = []
        self.parts: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden:
            self.skipped.append(tag)

    def handle_endtag(self, tag):
        if self.skipped and tag == self.skipped[-1]:
            self.skipped.pop()

    def handle_data(self, data):
        if not self.skipped and data.strip():
            self.parts.append(data.strip())


class ChangelogText(HTMLParser):
    def __init__(self, label: str):
        super().__init__()
        self.label = label
        self.entries: list[str] = []
        self.entry_depth = 0
        self.date = ""
        self.title: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "li":
            if self.entry_depth:
                self.entry_depth += 1
            elif "data-entry" in fields and self.label in (fields.get("data-labels") or "").split():
                self.entry_depth = 1
                self.date = ""
        if self.entry_depth != 1:
            return
        if tag == "time" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields.get("datetime") or ""):
            self.date = fields["datetime"]
        if tag == "a" and self.date and re.fullmatch(r"/changelog/\d{4}-\d{2}-\d{2}-[^/]+/", fields.get("href") or ""):
            self.title = []

    def handle_endtag(self, tag):
        if tag == "a" and self.title is not None:
            title = " ".join(" ".join(self.title).split())
            if title:
                self.entries.append(f"{self.date} | {title}")
            self.title = None
            self.date = ""
        if tag == "li" and self.entry_depth:
            self.entry_depth -= 1
            if not self.entry_depth:
                self.title = None

    def handle_data(self, data):
        if self.title is not None:
            self.title.append(data)


def extract_page_text(url: URL, content_type: str, page: str) -> str:
    if content_type == "text/plain":
        return " ".join(page.split())[:MAX_PAGE_CHARS]
    label = changelog_label(url)
    if label:
        # The Changelog renders all labels in HTML and filters the list in the browser.
        changelog = ChangelogText(label)
        changelog.feed(page)
        changelog.close()
        if not changelog.entries:
            raise WebError("No matching GitHub Changelog entries could be read.")
        return "\n".join(changelog.entries)[:MAX_CHANGELOG_CHARS]
    parser = PageText()
    parser.feed(page)
    parser.close()
    return " ".join(" ".join(parser.parts).split())[:MAX_PAGE_CHARS]


async def fetch_public_page(address: str) -> tuple[str, str]:
    try:
        url = validate_url(URL(address))
        timeout = ClientTimeout(total=8, connect=3)
        connector = TCPConnector(resolver=PublicResolver(), use_dns_cache=False)
        async with asyncio.timeout(15), ClientSession(
            connector=connector, timeout=timeout, trust_env=False,
            cookie_jar=DummyCookieJar(), auto_decompress=False,
            headers={"Accept": "text/html,application/xhtml+xml,text/plain", "Accept-Encoding": "identity"},
        ) as client:
            for hop in range(MAX_REDIRECTS + 1):
                async with client.get(url, allow_redirects=False) as response:
                    if response.status in REDIRECTS:
                        location = response.headers.get("Location")
                        if not location or hop == MAX_REDIRECTS:
                            raise WebError("The website did not resolve within the redirect limit.")
                        url = validate_url(url.join(URL(location)))
                        continue
                    if response.status != 200:
                        raise WebError(f"The website returned HTTP {response.status}.")
                    if response.content_type not in TEXT_TYPES or response.headers.get(
                        "Content-Encoding", "identity"
                    ).lower() != "identity":
                        raise WebError("Only uncompressed HTML and plain-text pages are supported.")
                    body = bytearray()
                    async for chunk in response.content.iter_chunked(8192):
                        body.extend(chunk)
                        if len(body) > MAX_PAGE_BYTES:
                            raise WebError("The website response exceeded 2 MiB.")
                    page = extract_page_text(url, response.content_type, body.decode("utf-8", errors="replace"))
                    if not page:
                        raise WebError("The website returned no readable text.")
                    return str(url), page
    except (ClientError, OSError, TimeoutError, ValueError):
        raise WebError("Could not retrieve the public HTTPS page.") from None
    raise WebError("The website did not resolve within the redirect limit.")
