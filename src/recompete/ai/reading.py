"""Gets plain text out of a company's website or document."""

from __future__ import annotations

import io
import ipaddress
import re
import socket
import zipfile
import zlib
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit
from xml.etree import ElementTree

import httpx

from recompete.sources.base import USER_AGENT

MAX_BYTES = 15_000_000
MAX_PAGES = 6  # of a website
MAX_PDF_PAGES = 150
ENOUGH = 200  # characters; less than this can't describe a company
USEFUL = re.compile(
    r"about|service|capabilit|solution|what-we-do|expertise|contract|industr|product|certif|naics"
    r"|who-we-are|government|federal|offering|specialt",
    re.I,
)


class ReadError(Exception):
    """Something the person can act on, in plain words."""


@dataclass
class Reading:
    text: str
    read: list[str] = field(default_factory=list)  # pages or file names
    title: str = ""


class _Page(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe"}
    BLOCK = {
        "p", "div", "li", "br", "tr", "section", "article", "header", "footer", "nav", "ul", "ol",
        "h1", "h2", "h3", "h4", "h5", "h6", "td", "th", "a", "button", "main", "aside", "dt", "dd",
    }  # fmt: skip

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[str] = []
        self.title = ""
        self._skipping = 0
        self._in_title = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag in self.SKIP:
            self._skipping += 1
        elif tag == "title":
            self._in_title = True
        elif tag == "a" and values.get("href"):
            self.links.append(values["href"])
        elif tag == "meta" and (values.get("name") or "").lower() == "description":
            self.parts.append((values.get("content") or "") + "\n")
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP:
            self._skipping = max(0, self._skipping - 1)
        elif tag == "title":
            self._in_title = False
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skipping:
            self.parts.append(data)


def _lines(text: str) -> list[str]:
    return [line for raw in text.splitlines() if (line := " ".join(raw.split()))]


def _is_public(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return (getattr(ip, "ipv4_mapped", None) or ip).is_global


def _public_addresses(url: httpx.URL) -> list[str]:
    """Where a site is. Refuses this computer and its network, so a page can't send us there."""
    try:
        port = url.port or (443 if url.scheme == "https" else 80)
        found = socket.getaddrinfo(url.host, port, type=socket.SOCK_STREAM)
    except (OSError, ValueError):
        raise ReadError(f"Couldn't find {url.host}. Check the address.") from None
    addresses = list(dict.fromkeys(str(info[4][0]) for info in found))
    if not all(map(_is_public, addresses)):
        raise ReadError("That address is on a private network, so it wasn't opened.")
    return addresses


class _PublicOnly(httpx.BaseTransport):
    """Connects to the exact address that was checked.

    Looking the name up a second time could give a different answer: a site can be public when it
    is checked and point at this computer a moment later.
    """

    def __init__(self, inner: httpx.BaseTransport | None = None):
        self.inner = inner or httpx.HTTPTransport()

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        name = request.url.raw_host.decode("ascii")
        problem: httpx.TransportError = httpx.ConnectError("No address")
        for address in _public_addresses(request.url):
            direct = httpx.Request(
                request.method,
                request.url.copy_with(host=address),
                headers=request.headers,  # still names the site
                extensions={**request.extensions, "sni_hostname": name},
            )
            try:
                return self.inner.handle_request(direct)
            except (httpx.ConnectError, httpx.ConnectTimeout) as err:
                problem = err
        raise problem

    def close(self) -> None:
        self.inner.close()


def _web_address(url: str) -> httpx.URL:
    try:
        parsed = httpx.URL(url)
    except (httpx.InvalidURL, ValueError):
        parsed = httpx.URL("")
    if parsed.scheme not in ("http", "https") or not parsed.host or b"%" in parsed.raw_host:
        raise ReadError("Enter a web address such as example.com.")
    return parsed


def _fetch(client: httpx.Client, url: str) -> tuple[str, str, bytes]:
    for _ in range(6):
        with client.stream("GET", _web_address(url)) as response:
            if response.is_redirect:
                try:
                    url = urljoin(url, response.headers.get("location", ""))
                except ValueError:
                    raise ReadError("That website redirects to a broken address.") from None
                continue
            if response.status_code in (401, 403, 429):
                raise ReadError(
                    "That website doesn't allow automated reading. "
                    "Paste its text or upload a document instead."
                )
            if response.status_code >= 400:
                raise ReadError(f"That page answered with an error ({response.status_code}).")
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_BYTES:
                    raise ReadError("That page is too large to read.")
            kind = response.headers.get("content-type", "").split(";")[0].strip().lower()
            return url, kind, bytes(body)
    raise ReadError("That address redirects too many times.")


def read_website(address: str, transport: httpx.BaseTransport | None = None) -> Reading:
    """The page given, plus a few others on the site that describe the work."""
    address = address.strip()
    if "://" not in address:
        address = f"https://{address}"
    with httpx.Client(
        timeout=20, headers={"User-Agent": USER_AGENT}, transport=_PublicOnly(transport)
    ) as client:
        try:
            home, kind, body = _fetch(client, address)
        except httpx.HTTPError:
            raise ReadError("Couldn't reach that website. Check the address.") from None
        if kind == "application/pdf":
            return Reading(_pdf(body), [home])
        first = _parse(body)
        reading = Reading("", [home], " ".join(first.title.split()))
        lines = _lines("".join(first.parts))
        host = urlsplit(home).hostname
        queue: list[str] = []
        for link in first.links:
            try:
                url = urldefrag(urljoin(home, link)).url
                parts = urlsplit(url)
            except ValueError:
                continue
            if parts.hostname == host and USEFUL.search(parts.path) and url not in (home, *queue):
                queue.append(url)
        for url in queue[: MAX_PAGES - 1]:
            try:
                final, kind, body = _fetch(client, url)
            except (ReadError, httpx.HTTPError):
                continue  # one broken page shouldn't stop the rest
            if urlsplit(final).hostname == host and "html" in kind:
                lines += _lines("".join(_parse(body).parts))
                reading.read.append(final)
    # Menus and footers repeat on every page.
    reading.text = "\n".join(dict.fromkeys(lines))
    if len(reading.text) < ENOUGH:
        raise ReadError(
            "That website has almost no readable text, which happens when it is built entirely "
            "in JavaScript. Paste its text or upload a document instead."
        )
    return reading


def _parse(body: bytes) -> _Page:
    page = _Page()
    page.feed(body.decode("utf-8", "replace"))
    return page


def _pdf(body: bytes) -> str:
    from pypdf import PdfReader

    try:
        pages = PdfReader(io.BytesIO(body)).pages
        text = "\n".join(p.extract_text() for p in pages[:MAX_PDF_PAGES])
    except Exception:  # odd files fail inside the parser in too many ways to list
        raise ReadError(
            "That PDF couldn't be read. It may be damaged, or need a password."
        ) from None
    return "\n".join(_lines(text))


def _docx(body: bytes) -> str:
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            if archive.getinfo("word/document.xml").file_size > 50_000_000:
                raise ReadError("That document is too large to read.")
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except (
        zipfile.BadZipFile,
        zlib.error,
        KeyError,
        ElementTree.ParseError,
        RuntimeError,  # needs a password
        NotImplementedError,  # packed in a way Python can't open
        EOFError,
    ):
        raise ReadError(
            "That Word document couldn't be read. It may be damaged, or need a password."
        ) from None
    paragraphs = ("".join(t.text or "" for t in p.iter(f"{w}t")) for p in root.iter(f"{w}p"))
    return "\n".join(_lines("\n".join(paragraphs)))


def read_document(name: str, body: bytes) -> Reading:
    kind = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if kind == "pdf":
        text = _pdf(body)
    elif kind == "docx":
        text = _docx(body)
    elif kind in ("txt", "md"):
        text = "\n".join(_lines(body.decode("utf-8", "replace")))
    else:
        raise ReadError("Use a PDF, Word (.docx) or plain text file.")
    if len(text) < ENOUGH:
        raise ReadError("That file has almost no text. A scanned document won't work.")
    return Reading(text, [name])
