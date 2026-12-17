from collections.abc import Callable
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.clients import postgres
from app.deals.enums import DealStage
from app.deals.models import Deal, DealStageHistory
from tests.app.deals.test_claim_api import _headers_of, _user_id_of
from tests.app.deals.test_deal_read_api import _close_with_amount, _deal_id_of

MEETING = {"scheduled": True, "at": "2026-07-20T05:00:00Z"}
CONTACT = {"name": "담당 주무관", "email": "contact@example.go.kr", "phone": "063-000-0000"}


def _stages(deal_id: UUID) -> list[DealStage]:
    """영업 건의 단계 진입 기록"""
    with postgres.transaction() as session:
        statement = select(DealStageHistory.stage).where(DealStageHistory.deal_id == deal_id)
        return list(session.scalars(statement.order_by(DealStageHistory.entered_at)))


def test_보낸_키만_바뀌고_수정된_건_전체를_돌려준다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    client.patch(f"/api/deals/{deal_id}", json={"targetProduct": "체성분분석기 1대"}, headers=auth_headers)

    response = client.patch(
        f"/api/deals/{deal_id}", json={"stage": "meeting", "meeting": MEETING, "contact": CONTACT}, headers=auth_headers
    )

    data = response.json()["data"]
    assert response.status_code == 200
    assert (data["targetProduct"], data["stage"]) == ("체성분분석기 1대", "meeting")
    assert data["meeting"] == MEETING
    assert data["contact"] == CONTACT


def test_단계가_바뀔_때만_진입_기록이_쌓인다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    before = len(_stages(deal_id))

    for stage in ("awaitingOrder", "awaitingOrder", "contacted"):
        client.patch(f"/api/deals/{deal_id}", json={"stage": stage}, headers=auth_headers)

    assert _stages(deal_id)[before:] == [DealStage.AWAITING_ORDER, DealStage.CONTACTED]
    with postgres.transaction() as session:
        deal = session.get_one(Deal, deal_id)
        assert deal.stage == DealStage.CONTACTED


def test_담당자_본인이_아니면_403이고_바뀌지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))

    response = client.patch(f"/api/deals/{deal_id}", json={"stage": "meeting"}, headers=_headers_of(make_user("kim")))

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert client.get(f"/api/deals/{deal_id}", headers=auth_headers).json()["data"]["stage"] == "assigned"


def test_미팅이_잡히지_않은_건에_연락처를_보내면_400이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))

    response = client.patch(f"/api/deals/{deal_id}", json={"contact": CONTACT}, headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "CONTACT_REQUIRES_MEETING"


def test_미팅을_안_잡힘으로_바꾸면_연락처가_지워진다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    client.patch(f"/api/deals/{deal_id}", json={"meeting": MEETING, "contact": CONTACT}, headers=auth_headers)

    data = client.patch(f"/api/deals/{deal_id}", json={"meeting": {"scheduled": False}}, headers=auth_headers).json()

    assert data["data"]["meeting"] == {"scheduled": False, "at": None}
    assert data["data"]["contact"] is None
    with postgres.transaction() as session:
        deal = session.get_one(Deal, deal_id)
        assert (deal.contact_name, deal.contact_email, deal.contact_phone) == (None, None, None)


def test_종결된_건은_단계를_바꿀_수_없고_closed로도_바꿀_수_없다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    closed = _close_with_amount(make_signal(owner_id=me))
    open_deal = _deal_id_of(make_signal(owner_id=me))

    reopened = client.patch(f"/api/deals/{closed}", json={"stage": "meeting"}, headers=auth_headers)
    closing = client.patch(f"/api/deals/{open_deal}", json={"stage": "closed"}, headers=auth_headers)

    assert (reopened.status_code, reopened.json()["error"]["code"]) == (400, "INVALID_REQUEST")
    assert (closing.status_code, closing.json()["error"]["code"]) == (400, "INVALID_REQUEST")


def test_잘못된_값은_400이고_입력값을_돌려주지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    bodies = (
        {"contact": {"name": "담당 주무관"}},
        {"contact": {"email": "not-an-email"}},
        {"contact": {"phone": "063) 000 0000"}},
        {"meeting": {"scheduled": True}},
        {"meeting": {"scheduled": False, "at": MEETING["at"]}},
        {"targetProduct": "가" * 101},
        {"stage": "won"},
    )

    for body in bodies:
        response = client.patch(f"/api/deals/{deal_id}", json=body, headers=auth_headers)

        assert response.status_code == 400, body
        assert response.json()["error"]["code"] == "INVALID_REQUEST"
        assert "not-an-email" not in response.text


def test_없는_영업_건_수정은_404다(client: TestClient, auth_headers: dict[str, str]):
    response = client.patch(
        "/api/deals/019b2a4e-7c31-7d5a-9f3e-2b6c8d1e4f70", json={"stage": "meeting"}, headers=auth_headers
    )

    assert response.status_code == 404
