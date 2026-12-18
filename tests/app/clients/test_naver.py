import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest

from app.clients import naver


def _patch_get(monkeypatch: pytest.MonkeyPatch, response: Any) -> list[dict[str, Any]]:
    """네이버 호출을 가짜로 바꾸고 보낸 조회값과 헤더를 모은다"""
    sent: list[dict[str, Any]] = []

    async def _get(self: httpx2.AsyncClient, url: str, params: dict[str, Any], headers: dict[str, str]) -> httpx2.Response:
        """조회값을 적어 두고 정해 둔 응답 반환"""
        sent.append({"params": params, "headers": headers})
        return response(httpx2.Request("GET", url, params=params))

    monkeypatch.setattr(httpx2.AsyncClient, "get", _get)
    return sent


def test_최신순으로_검색해_원문_주소와_태그_없는_제목을_돌려주고_없으면_네이버_주소를_쓴다(monkeypatch: pytest.MonkeyPatch):
    items = [
        {"originallink": "https://news.example.com/1", "link": "https://n.news.naver.com/1", "title": "횡성 <b>치유의 숲</b> &quot;첫 삽&quot;"},
        {"originallink": "", "link": "https://n.news.naver.com/2", "title": "개소"},
    ]
    sent = _patch_get(monkeypatch, lambda request: httpx2.Response(200, json={"items": items}, request=request))

    urls = asyncio.run(naver.search_news("치유의 숲", 500))

    assert urls == [("https://news.example.com/1", '횡성 치유의 숲 "첫 삽"'), ("https://n.news.naver.com/2", "개소")]
    assert sent[0]["params"] == {"query": "치유의 숲", "display": 100, "sort": "date"}
    assert set(sent[0]["headers"]) == {"X-NCP-APIGW-API-KEY-ID", "X-NCP-APIGW-API-KEY"}


def test_검색이_실패하면_키_없이_검색어만_담아_알린다(monkeypatch: pytest.MonkeyPatch):
    _patch_get(monkeypatch, lambda request: httpx2.Response(401, json={"error": {}}, request=request))

    with pytest.raises(RuntimeError, match="네이버 뉴스 검색 실패 치유의 숲: HTTPStatusError") as raised:
        asyncio.run(naver.search_news("치유의 숲", 10))

    assert raised.value.__cause__ is None


def test_기준_시각을_주면_그_뒤에_나온_기사만_돌려준다(monkeypatch: pytest.MonkeyPatch):
    items = [
        {"originallink": "https://news.example.com/new", "title": "새 기사", "pubDate": "Fri, 18 Dec 2026 10:00:00 +0900"},
        {"originallink": "https://news.example.com/old", "title": "옛 기사", "pubDate": "Fri, 18 Dec 2026 08:59:00 +0900"},
    ]
    _patch_get(monkeypatch, lambda request: httpx2.Response(200, json={"items": items}, request=request))

    urls = asyncio.run(naver.search_news("치유의 숲", 10, datetime(2026, 12, 18, 0, 0, tzinfo=UTC)))

    assert urls == [("https://news.example.com/new", "새 기사")]
