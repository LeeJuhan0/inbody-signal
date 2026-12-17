import asyncio
from datetime import date
from typing import Any

import httpx2
import pytest

from app.clients import g2b
from app.core.config import get_settings

_ITEM = {
    "bidNtceNo": "R26BK01759983",
    "bidNtceOrd": "000",
    "bidNtceDt": "2026-10-07 13:44:56",
    "bidNtceNm": "유덕건강생활지원센터 기초건강 및 체력측정장비 구입",
    "ntceInsttNm": "예시시 서구 보건소",
    "dminsttNm": "예시시 서구 보건소",
    "dtilPrdctClsfcNoNm": "체지방측정기",
    "asignBdgtAmt": "47000000.0",
    "ntceKindNm": "등록공고",
    "ntceInsttOfclNm": "",
    "ntceInsttOfclTelNo": "",
    "bidNtceDtlUrl": "https://www.g2b.go.kr/notice/R26BK01759983",
}


def _patch_get(monkeypatch: pytest.MonkeyPatch, handler: Any) -> list[dict[str, Any]]:
    """나라장터 호출을 가짜로 바꾸고 보낸 조회값을 모은다"""
    sent: list[dict[str, Any]] = []

    async def _get(self: httpx2.AsyncClient, url: str, params: dict[str, Any]) -> httpx2.Response:
        """조회값을 적어 두고 정해 둔 응답 반환"""
        sent.append(params)
        return handler(httpx2.Request("GET", url, params=params))

    monkeypatch.setattr(httpx2.AsyncClient, "get", _get)
    return sent


def test_기간을_7일씩_나눠_세_품목을_조회하고_같은_공고는_한_번만_돌려준다(monkeypatch: pytest.MonkeyPatch):
    body = {"response": {"body": {"items": [_ITEM], "totalCount": 1}}}
    sent = _patch_get(monkeypatch, lambda request: httpx2.Response(200, json=body, request=request))

    notices = asyncio.run(g2b.list_notices(date(2026, 10, 1), date(2026, 10, 10)))

    assert [(params["inqryBgnDt"], params["inqryEndDt"]) for params in sent[::3]] == [
        ("202610010000", "202610072359"),
        ("202610080000", "202610102359"),
    ]
    assert len(sent) == 6
    assert notices == [
        {
            "bid_notice_no": "R26BK01759983-000",
            "notice_date": date(2026, 10, 7),
            "title": "유덕건강생활지원센터 기초건강 및 체력측정장비 구입",
            "notice_org": "예시시 서구 보건소",
            "demand_org": "예시시 서구 보건소",
            "product_name": "체지방측정기",
            "budget_krw": 47_000_000,
            "kind": "등록공고",
            "official_name": None,
            "official_phone": None,
            "notice_url": "https://www.g2b.go.kr/notice/R26BK01759983",
        }
    ]


def test_조회가_실패하면_오류_문구에_인증키가_들어가지_않는다(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DATA_GO_KR_KEY", "secret-service-key")
    get_settings.cache_clear()
    _patch_get(monkeypatch, lambda request: httpx2.Response(500, request=request))

    with pytest.raises(RuntimeError) as raised:
        asyncio.run(g2b.list_notices(date(2026, 10, 1), date(2026, 10, 1)))

    get_settings.cache_clear()
    assert "secret-service-key" not in str(raised.value)
    assert raised.value.__cause__ is None
