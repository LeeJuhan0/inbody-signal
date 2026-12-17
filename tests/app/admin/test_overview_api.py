from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import update

from app.admin import service
from app.clients import postgres
from app.core import clock
from app.signals.enums import TopicType
from app.signals.models import Signal
from tests.app.deals.test_claim_api import _user_id_of

WON = {"inbodyWon": True, "orgPurchased": "yes", "purchaseRoute": "mall", "contractAmountKrw": 47000000}
LOST = {"inbodyWon": False, "orgPurchased": "no", "purchaseRoute": "none"}


def _aggregate(days: int = 7) -> None:
    """일별 통계를 다시 계산"""
    with postgres.transaction() as session:
        service.aggregate_stats(session, days)


def _close(client: TestClient, headers: dict[str, str], signal_id: UUID, body: dict[str, object]) -> None:
    """기사를 맡고 결과를 기록"""
    deal_id = client.post(f"/api/signals/{signal_id}/claim", headers=headers).json()["data"]["dealId"]
    client.post(f"/api/deals/{deal_id}/result", json=body, headers=headers)


def test_머리_숫자는_집계된_일별_통계를_더한다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    _close(client, auth_headers, make_signal(), WON)
    _close(client, auth_headers, make_signal(), LOST)
    client.post(f"/api/signals/{make_signal()}/claim", headers=auth_headers)
    make_signal(days_until_open=400)
    make_signal(topic_type=TopicType.OTHER)
    body = {"type": "bug", "title": "제목", "content": "내용"}
    client.post("/api/inquiries", json=body, headers=auth_headers)
    _aggregate()
    _aggregate()

    response = client.get("/api/admin/overview", headers=admin_headers)

    data = response.json()["data"]
    today = clock.today_kst()
    assert response.status_code == 200
    assert data["period"] == {"from": (today - timedelta(days=89)).isoformat(), "to": today.isoformat()}
    assert data["statsUpdatedAt"] is not None
    assert data["collectedCount"] == 5
    assert data["tierCounts"] == {"now": 3, "watch": 1, "lowered": 1}
    assert (data["claimedCount"], data["closedCount"], data["wonCount"]) == (3, 2, 1)
    assert data["contractAmountKrw"] == 47000000
    assert data["openInquiryCount"] == 1


def test_기간_밖의_날은_더하지_않고_집계_전에는_0이다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    before = client.get("/api/admin/overview", headers=admin_headers).json()["data"]
    signal_id = make_signal()
    with postgres.transaction() as session:
        three_days_ago = clock.now_utc() - timedelta(days=3)
        session.execute(update(Signal).where(Signal.id == signal_id).values(created_at=three_days_ago))
    make_signal()
    _aggregate()
    today = clock.today_kst().isoformat()

    only_today = client.get("/api/admin/overview", params={"from": today, "to": today}, headers=admin_headers)

    assert (before["collectedCount"], before["statsUpdatedAt"]) == (0, None)
    assert only_today.json()["data"]["collectedCount"] == 1
    assert client.get("/api/admin/overview", headers=admin_headers).json()["data"]["collectedCount"] == 2


def test_집계_범위_밖의_날은_다시_계산하지_않는다(
    client: TestClient, admin_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()
    with postgres.transaction() as session:
        ten_days_ago = clock.now_utc() - timedelta(days=10)
        session.execute(update(Signal).where(Signal.id == signal_id).values(created_at=ten_days_ago))
    _aggregate(days=7)

    assert client.get("/api/admin/overview", headers=admin_headers).json()["data"]["collectedCount"] == 0
    _aggregate(days=14)
    assert client.get("/api/admin/overview", headers=admin_headers).json()["data"]["collectedCount"] == 1


def test_기간이_거꾸로거나_형식이_틀리면_400이고_관리자가_아니면_403이다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    for params in ({"from": "2026-07-02", "to": "2026-07-01"}, {"from": "2026/07/01"}, {"to": "어제"}):
        response = client.get("/api/admin/overview", params=params, headers=admin_headers)

        assert (response.status_code, response.json()["error"]["code"]) == (400, "INVALID_REQUEST"), params
    assert client.get("/api/admin/overview", headers=auth_headers).status_code == 403
