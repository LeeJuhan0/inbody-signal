import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx2

_TIMEOUT_SECONDS = 10
_MAX_BYTES = 2_000_000
_MAX_REDIRECTS = 3
_MAX_BODY_CHARS = 50_000
_MIN_BODY_CHARS = 200
_MIN_BLOCK_CHARS = 30
_USER_AGENT = "Mozilla/5.0 (compatible; signal-article-fetcher)"
_SKIPPED_TAGS = {"script", "style", "noscript", "nav", "header", "footer", "aside", "form", "button"}
_BLOCK_TAGS = {"p", "div", "br", "li", "td", "article", "section"}
_CHARSET = re.compile(rb"charset=[\"']?([\w-]+)", re.IGNORECASE)
_SPACES = re.compile(r"\s+")


class ArticleFetchError(Exception):
    """기사 원문을 가져오지 못함"""


@dataclass(frozen=True)
class Article:
    """기사 페이지에서 읽은 값"""

    title: str
    body: str
    publisher: str | None
    published_at: date | None


async def fetch(url: str) -> Article:
    """기사 주소에서 제목과 본문 수집"""
    try:
        html = await _download(url)
    except (httpx2.HTTPError, OSError, ValueError) as error:
        raise ArticleFetchError(str(error)) from error
    article = await asyncio.to_thread(parse, html)

    if not article.title or len(article.body) < _MIN_BODY_CHARS:
        raise ArticleFetchError("본문이 너무 짧음")

    return article


def parse(html: str) -> Article:
    """HTML 에서 제목 본문 언론사 발행일 추출"""
    parser = _ArticleParser()
    parser.feed(html)
    blocks = [_SPACES.sub(" ", block).strip() for block in parser.blocks]
    body = "\n".join(block for block in blocks if len(block) >= _MIN_BLOCK_CHARS)[:_MAX_BODY_CHARS]
    publisher = (parser.meta.get("og:site_name") or "").strip()[:100] or None
    title = _SPACES.sub(" ", parser.meta.get("og:title") or parser.title).strip()
    return Article(
        title=title.removesuffix(f" - {publisher}")[:300],
        body=body,
        publisher=publisher,
        published_at=_date_of(parser.meta.get("article:published_time")),
    )


async def _download(url: str) -> str:
    """리다이렉트마다 주소를 검사하며 HTML 받기"""
    async with httpx2.AsyncClient(timeout=_TIMEOUT_SECONDS, headers={"User-Agent": _USER_AGENT}) as client:
        for _ in range(_MAX_REDIRECTS + 1):
            status_code, headers, content = await _get(client, url)

            if status_code in (301, 302, 303, 307, 308) and "location" in headers:
                url = urljoin(url, headers["location"])
                continue

            if status_code != 200:
                raise ValueError(f"응답 코드 {status_code}")

            return _decode(headers.get("content-type", ""), content)

    raise ValueError("리다이렉트가 너무 많음")


async def _get(client: httpx2.AsyncClient, url: str) -> tuple[int, httpx2.Headers, bytes]:
    """검사한 공인 IP 로만 연결해 응답 받기"""
    parts = urlsplit(url)

    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("http(s) 주소가 아님")

    port = parts.port or (443 if parts.scheme == "https" else 80)
    address = await _public_address(parts.hostname, port)
    host = f"[{address}]" if ":" in address else address
    request = client.build_request(
        "GET",
        parts._replace(netloc=f"{host}:{port}", fragment="").geturl(),
        headers={"Host": parts.netloc},
        extensions={"sni_hostname": parts.hostname},
    )
    response = await client.send(request, stream=True)
    try:
        chunks: list[bytes] = []
        async for chunk in response.aiter_bytes():
            chunks.append(chunk)

            if sum(len(piece) for piece in chunks) > _MAX_BYTES:
                raise ValueError("응답이 너무 큼")

        return response.status_code, response.headers, b"".join(chunks)
    finally:
        await response.aclose()


async def _public_address(hostname: str, port: int) -> str:
    """호스트가 공인 IP 로만 풀릴 때 그 주소"""
    infos = await asyncio.get_running_loop().getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    addresses = [str(info[4][0]) for info in infos]

    if not addresses or not all(ipaddress.ip_address(address).is_global for address in addresses):
        raise ValueError("내부 주소로는 연결하지 않음")

    return addresses[0]


def _decode(content_type: str, content: bytes) -> str:
    """헤더나 meta 의 문자 인코딩으로 디코딩"""
    found = _CHARSET.search(content_type.encode() + content[:2048])
    try:
        return content.decode(found.group(1).decode() if found else "utf-8", errors="replace")
    except LookupError:
        return content.decode("utf-8", errors="replace")


def _date_of(value: str | None) -> date | None:
    """ISO 시각 문자열의 날짜 부분"""
    try:
        return date.fromisoformat((value or "")[:10])
    except ValueError:
        return None


class _ArticleParser(HTMLParser):
    """meta 값과 제목, 글 덩어리를 모으는 파서"""

    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.title = ""
        self.blocks: list[str] = [""]
        self._skipped_depth = 0
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """meta 수집, 건너뛸 태그와 덩어리 경계 표시"""
        values = dict(attrs)
        key = values.get("property") or values.get("name")
        content = values.get("content")

        if tag == "meta" and key and content:
            self.meta.setdefault(key, content)
        elif tag in _SKIPPED_TAGS:
            self._skipped_depth += 1
        elif tag == "title":
            self._in_title = True
        elif tag in _BLOCK_TAGS:
            self.blocks.append("")

    def handle_endtag(self, tag: str) -> None:
        """건너뛰기 해제와 덩어리 경계 표시"""
        if tag in _SKIPPED_TAGS:
            self._skipped_depth = max(0, self._skipped_depth - 1)
        elif tag == "title":
            self._in_title = False
        elif tag in _BLOCK_TAGS:
            self.blocks.append("")

    def handle_data(self, data: str) -> None:
        """제목이나 현재 덩어리에 글자 추가"""
        if self._in_title:
            self.title += data
        elif not self._skipped_depth:
            self.blocks[-1] += data
