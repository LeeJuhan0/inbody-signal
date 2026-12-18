from collections.abc import Callable
from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.bids.models import BidNotice
from app.cases.models import SignalEval
from app.core import ids
from app.feed.enums import EvalLabel
from tests import database


def _past_case(facility_type: str, budget_krw: int | None) -> None:
    """공고 예산이 있는 과거 사례 한 건 저장"""
    notice_no = f"R24BK{ids.new_id().hex[-8:]}"
    with database.transaction() as session:
        session.add(BidNotice(bid_notice_no=notice_no, notice_date=date(2024, 6, 1), title="구매", budget_krw=budget_krw))
        session.add(
            SignalEval(
                article_url=f"https://news.example.com/{notice_no}",
                article_title="과거 기사",
                published_at=date(2024, 5, 1),
                org_name="다른시",
                facility_type=facility_type,
                label=EvalLabel.POSITIVE,
                bid_notice_no=notice_no,
                confirmed_at=date(2026, 12, 16),
            )
        )


def test_기사별_청크는_칸이_비면_null이고_요청한_순서로_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    filled = make_signal(chunks={"need": "치유센터와 숲길을 갖춘다.", "summary": "시장이 현장을 점검했다.", "topic": "계획"})
    empty = make_signal()

    params = {"signalIds": [str(empty), str(filled)]}
    items = client.get("/api/cases/chunks", params=params, headers=auth_headers).json()["data"]["items"]

    assert [item["signalId"] for item in items] == [str(empty), str(filled)]
    assert set(items[0]["chunks"].values()) == {None}
    assert items[1]["chunks"] == {
        "budgetAmount": None,
        "budgetStage": None,
        "need": "치유센터와 숲길을 갖춘다.",
        "timeline": None,
        "summary": "시장이 현장을 점검했다.",
    }


def test_금액_범위는_같은_시설_유형의_과거_공고_예산에서_낸다(client: TestClient, auth_headers: dict[str, str]):
    for budget_krw in (47_000_000, 94_955_000, 62_000_000, None):
        _past_case("healingForest", budget_krw)
    _past_case("publicHealthCenter", 5_000_000)

    params = {"facilityTypes": ["healingForest", "seniorCenter"]}
    items = client.get("/api/cases/price-ranges", params=params, headers=auth_headers).json()["data"]["items"]

    assert items == [{"facilityType": "healingForest", "minKrw": 47_000_000, "maxKrw": 94_955_000, "caseCount": 3}]


def test_묶음_조회는_값이_없으면_400이고_토큰이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    for path in ("/api/cases/chunks", "/api/cases/price-ranges", "/api/cases/similar"):
        assert client.get(path, headers=auth_headers).status_code == 400
    assert client.get("/api/cases/chunks", params={"signalIds": ["아이디"]}, headers=auth_headers).status_code == 400
    assert client.get("/api/cases/similar", params={"signalId": str(ids.new_id())}).status_code == 401
