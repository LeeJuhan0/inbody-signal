from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.admin import service
from app.bids.enums import ProcurementStatus
from app.bids.models import SignalProcurement
from app.clients import postgres
from app.core import clock, ids
from app.deals.models import Deal
from app.signals.enums import TopicType
from app.signals.models import Signal
from tests.app.deals.test_claim_api import _headers_of, _user_id_of

WON = {"inbodyWon": True, "orgPurchased": "yes", "purchaseRoute": "mall", "contractAmountKrw": 47000000}


def _aggregate() -> None:
    """일별 통계를 다시 계산"""
    with postgres.transaction() as session:
        service.aggregate_stats(session, 7)


def _claim(client: TestClient, headers: dict[str, str], signal_id: UUID) -> str:
    """기사를 맡고 영업 건 id 돌려주기"""
    return client.post(f"/api/signals/{signal_id}/claim", headers=headers).json()["data"]["dealId"]


def _set_notice_in(signal_id: UUID, days: int) -> None:
    """오늘부터 며칠 뒤에 같은 시설 공고가 올라온 것으로 저장"""
    with postgres.transaction() as session:
        notice_date = clock.today_kst() + timedelta(days=days)
        session.add(
            SignalProcurement(signal_id=signal_id, status=ProcurementStatus.NOTICE_POSTED, first_notice_date=notice_date)
        )


def test_담당자별_현황은_담당_건이_있는_사람만_건수_많은_순으로_준다(
    client: TestClient,
    auth_headers: dict[str, str],
    admin_headers: dict[str, str],
    make_signal: Callable[..., UUID],
    make_user: Callable[..., UUID],
):
    me = _user_id_of(auth_headers)
    kim = make_user("kim")
    early = make_signal()
    with postgres.transaction() as session:
        session.execute(update(Signal).where(Signal.id == early).values(created_at=clock.now_utc() - timedelta(days=2)))
    _set_notice_in(early, 21)
    won_deal = _claim(client, auth_headers, early)
    client.post(f"/api/deals/{won_deal}/result", json=WON, headers=auth_headers)
    stale_deal = _claim(client, auth_headers, make_signal())
    with postgres.transaction() as session:
        long_ago = clock.now_utc() - timedelta(days=31)
        session.execute(update(Deal).where(Deal.id == UUID(stale_deal)).values(stage_changed_at=long_ago))
    _claim(client, _headers_of(kim), make_signal())
    make_user("idle")
    _aggregate()

    response = client.get("/api/admin/reps", headers=admin_headers)

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["staleDays"] == 30
    assert [row["userId"] for row in data["rows"]] == [str(me), str(kim)]
    assert data["rows"][0] == {
        "userId": str(me),
        "name": "홍길동",
        "claimedCount": 2,
        "openCount": 1,
        "closedCount": 1,
        "wonCount": 1,
        "medianDaysToClaim": 1.0,
        "medianDaysToClose": 0.0,
        "medianLeadDays": 21.0,
        "staleCount": 1,
        "contractAmountKrw": 47000000,
    }
    assert (data["rows"][1]["medianDaysToClose"], data["rows"][1]["medianLeadDays"]) == (None, None)


def test_건별_타임라인은_단계마다_처음_들어간_날을_준다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    signal_id = make_signal()
    _set_notice_in(signal_id, 5)
    deal_id = _claim(client, auth_headers, signal_id)
    for stage in ("meeting", "contacted", "meeting"):
        client.patch(f"/api/deals/{deal_id}", json={"stage": stage}, headers=auth_headers)
    body = {"meeting": {"scheduled": True, "at": "2026-07-20T05:00:00Z"}, "contact": {"phone": "063-000-0000"}}
    client.patch(f"/api/deals/{deal_id}", json=body, headers=auth_headers)
    client.post(f"/api/deals/{deal_id}/result", json=WON, headers=auth_headers)
    open_deal = _claim(client, auth_headers, make_signal())

    response = client.get(f"/api/admin/reps/{me}/deals", headers=admin_headers)

    data = response.json()["data"]
    today = clock.today_kst().isoformat()
    closed = data["items"][1]
    assert response.status_code == 200
    assert data["user"] == {"userId": str(me), "name": "홍길동"}
    assert [item["dealId"] for item in data["items"]] == [open_deal, deal_id]
    assert closed["stageDates"] == {
        "assigned": today,
        "contacted": today,
        "meeting": today,
        "quoted": None,
        "awaitingOrder": None,
        "closed": today,
    }
    assert (closed["signalTitle"], closed["orgName"], closed["leadDays"]) == ("치유의 숲 조성", "예시시", 5)
    assert closed["result"] == {"inbodyWon": True, "orgPurchased": "yes", "purchaseRoute": "mall"}
    assert (closed["contractAmountKrw"], closed["closedAt"] is not None) == (47000000, True)
    assert (data["items"][0]["result"], data["items"][0]["closedAt"], data["items"][0]["noticeDate"]) == (None, None, None)
    assert "063-000-0000" not in response.text
    assert data["page"] == {"page": 1, "size": 20, "totalItems": 2, "totalPages": 1}
    assert client.get(f"/api/admin/reps/{ids.new_id()}/deals", headers=admin_headers).status_code == 404


def test_효과_지표는_공고보다_앞선_정도와_절약_추정과_계약_금액을_준다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    ahead = make_signal()
    behind = make_signal()
    _set_notice_in(ahead, 21)
    _set_notice_in(behind, -3)
    won_deal = _claim(client, auth_headers, ahead)
    _claim(client, auth_headers, behind)
    _claim(client, auth_headers, make_signal())
    client.post(f"/api/deals/{won_deal}/result", json=WON, headers=auth_headers)
    make_signal(topic_type=TopicType.OTHER)
    make_signal(topic_type=TopicType.OTHER)
    _aggregate()

    response = client.get("/api/admin/impact", headers=admin_headers)

    data = response.json()["data"]
    month = clock.today_kst().strftime("%Y-%m")
    assert response.status_code == 200
    assert data["leadTime"] == {"medianLeadDays": 9.0, "dealsBeforeNotice": {"value": 0.5, "count": 1, "total": 2}}
    assert data["screening"] == {
        "loweredCount": 2,
        "estimatedMinutesSaved": 20,
        "formula": "loweredCount × minutesPerArticle",
        "assumptions": {"minutesPerArticle": 10},
    }
    assert data["revenue"] == {
        "wonCount": 1,
        "contractAmountKrw": 47000000,
        "byFacilityType": [{"facilityType": "healingForest", "wonCount": 1, "contractAmountKrw": 47000000}],
        "byMonth": [{"month": month, "wonCount": 1, "contractAmountKrw": 47000000}],
    }


def test_건이_없으면_비율과_중앙값은_null이고_기간이_거꾸로면_400이다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    data = client.get("/api/admin/impact", headers=admin_headers).json()["data"]
    reversed_period = {"from": "2026-07-02", "to": "2026-07-01"}

    assert data["leadTime"] == {"medianLeadDays": None, "dealsBeforeNotice": {"value": None, "count": 0, "total": 0}}
    assert data["revenue"]["byMonth"] == []
    assert client.get("/api/admin/reps", headers=admin_headers).json()["data"]["rows"] == []
    assert client.get("/api/admin/reps", params=reversed_period, headers=admin_headers).status_code == 400
    assert client.get("/api/admin/impact", params=reversed_period, headers=admin_headers).status_code == 400
    assert client.get("/api/admin/reps", headers=auth_headers).status_code == 403
