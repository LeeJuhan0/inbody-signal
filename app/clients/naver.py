import html
import re
from datetime import datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx2

from app.core.config import get_settings

_URL = "https://naverapihub.apigw.ntruss.com/search/v1/news"
_MAX_DISPLAY = 100
_TIMEOUT_SECONDS = 20
_TAG = re.compile(r"<[^>]+>")


async def search_news(query: str, limit: int, since: datetime | None = None) -> list[tuple[str, str]]:
    """검색어의 최신 뉴스 원문 주소와 제목을 최신순으로"""
    settings = get_settings()
    headers = {"X-NCP-APIGW-API-KEY-ID": settings.naver_client_id, "X-NCP-APIGW-API-KEY": settings.naver_client_secret}
    params: dict[str, Any] = {"query": query, "display": min(limit, _MAX_DISPLAY), "sort": "date"}
    try:
        async with httpx2.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
            response = await client.get(_URL, params=params, headers=headers)
        items = response.raise_for_status().json()["items"]
        items = [item for item in items if since is None or parsedate_to_datetime(item["pubDate"]) >= since]
    except (httpx2.HTTPError, KeyError, ValueError) as error:
        raise RuntimeError(f"네이버 뉴스 검색 실패 {query}: {type(error).__name__}") from None
    return [(item.get("originallink") or item["link"], html.unescape(_TAG.sub("", item.get("title") or ""))) for item in items]
