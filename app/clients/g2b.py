from datetime import date, timedelta
from typing import Any

import httpx2

from app.core.config import get_settings

_URL = "https://apis.data.go.kr/1230000/ad/BidPublicInfoService02/getBidPblancListInfoThngPPSSrch02"
_PRODUCT_NOS = ("4218270501", "4921189001", "4921180901")
_PAGE_SIZE = 100
_MAX_DAYS_PER_QUERY = 7
_TIMEOUT_SECONDS = 60


async def list_notices(start: date, end: date) -> list[dict[str, Any]]:
    """기간 안의 세 품목 입찰공고를 공고 칸 값으로"""
    notices: dict[str, dict[str, Any]] = {}
    async with httpx2.AsyncClient(timeout=_TIMEOUT_SECONDS) as client:
        while start <= end:
            last = min(start + timedelta(days=_MAX_DAYS_PER_QUERY - 1), end)
            for product_no in _PRODUCT_NOS:
                for item in await _list_items(client, product_no, start, last):
                    values = _values(item)
                    notices.setdefault(values["bid_notice_no"], values)
            start = last + timedelta(days=1)
    return list(notices.values())


async def _list_items(client: httpx2.AsyncClient, product_no: str, start: date, end: date) -> list[dict[str, Any]]:
    """품목 하나의 한 주 공고를 끝 쪽까지 조회"""
    items: list[dict[str, Any]] = []
    page = 1
    while True:
        params = {
            "ServiceKey": get_settings().data_go_kr_key,
            "type": "json",
            "numOfRows": _PAGE_SIZE,
            "pageNo": page,
            "inqryDiv": 1,
            "inqryBgnDt": f"{start:%Y%m%d}0000",
            "inqryEndDt": f"{end:%Y%m%d}2359",
            "dtilPrdctClsfcNo": product_no,
        }
        try:
            response = await client.get(_URL, params=params)
            body = response.raise_for_status().json()["response"]["body"]
        except (httpx2.HTTPError, KeyError, ValueError) as error:
            raise RuntimeError(f"나라장터 조회 실패 {start}~{end} {product_no}: {type(error).__name__}") from None
        items += body.get("items") or []

        if len(items) >= int(body.get("totalCount") or 0):
            return items

        page += 1


def _values(item: dict[str, Any]) -> dict[str, Any]:
    """응답 한 건을 입찰공고 칸 값으로"""
    budget = item.get("asignBdgtAmt")
    return {
        "bid_notice_no": f"{item['bidNtceNo']}-{item['bidNtceOrd']}",
        "notice_date": date.fromisoformat(item["bidNtceDt"][:10]),
        "title": item["bidNtceNm"][:300],
        "notice_org": (item.get("ntceInsttNm") or "")[:100] or None,
        "demand_org": (item.get("dminsttNm") or "")[:100] or None,
        "product_name": (item.get("dtilPrdctClsfcNoNm") or "")[:100] or None,
        "budget_krw": int(float(budget)) if budget else None,
        "kind": (item.get("ntceKindNm") or "")[:30] or None,
        "official_name": (item.get("ntceInsttOfclNm") or "")[:50] or None,
        "official_phone": (item.get("ntceInsttOfclTelNo") or "")[:30] or None,
        "notice_url": (item.get("bidNtceDtlUrl") or item.get("bidNtceUrl") or "")[:500] or None,
    }
