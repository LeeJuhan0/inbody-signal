from collections.abc import Callable
from uuid import UUID

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import utils
from app.core import clock, ids
from app.core.config import get_settings
from app.deals.enums import DealStage
from app.deals.models import Deal, DealStageHistory
from app.feed.enums import Tier, TopicType
from tests import database


def _url(signal_id: UUID) -> str:
    """기사의 담당 지정 주소"""
    return f"/api/signals/{signal_id}/claim"


def _user_id_of(auth_headers: dict[str, str]) -> UUID:
    """토큰 헤더에 든 사용자 id"""
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    return UUID(jwt.decode(token, options={"verify_signature": False})["sub"])


def _headers_of(user_id: UUID) -> dict[str, str]:
    """다른 사용자의 Access 토큰 헤더"""
    token = utils.issue_access_token(user_id, ids.new_id(), clock.now_utc(), get_settings().jwt_private_key, "test")
    return {"Authorization": f"Bearer {token}"}


def test_맡으면_201이고_영업_건이_첫_단계로_생긴다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    signal_id = make_signal()

    response = client.post(_url(signal_id), headers=auth_headers)

    data = response.json()["data"]
    with database.transaction() as session:
        deal = session.scalars(select(Deal)).one()
        history = session.scalars(select(DealStageHistory)).one()
    assert response.status_code == 201
    assert data == {
        "dealId": str(deal.id),
        "signalId": str(signal_id),
        "owner": {"userId": str(me), "name": "홍길동"},
        "stage": "assigned",
        "tier": "watch",
        "tierReason": "담당자 지정됨: 홍길동",
    }
    assert (deal.signal_id, deal.owner_id, deal.stage) == (signal_id, me, DealStage.ASSIGNED)
    assert (history.deal_id, history.stage, history.changed_by_id) == (deal.id, DealStage.ASSIGNED, me)
    assert history.entered_at == deal.stage_changed_at
    assert (deal.claimed_tier, deal.claimed_lowered_reason) == (Tier.NOW, None)


def test_맡은_기사는_지금_연락에서_지켜보기로_옮겨진다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()

    client.post(_url(signal_id), headers=auth_headers)

    feed = client.get("/api/signals", params={"tier": "watch"}, headers=auth_headers).json()["data"]
    assert feed["counts"] == {"now": 0, "watch": 1, "lowered": 0}
    owners = client.get("/api/deals/owners", params={"signalIds": [str(signal_id)]}, headers=auth_headers)
    assert owners.json()["data"]["items"] == [
        {"signalId": str(signal_id), "owner": {"userId": str(_user_id_of(auth_headers)), "name": "홍길동"}}
    ]


def test_이미_담당자가_있으면_409이고_그_담당자를_알린다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    signal_id = make_signal()
    client.post(_url(signal_id), headers=auth_headers)

    response = client.post(_url(signal_id), headers=_headers_of(make_user(login_id="kim")))

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "SIGNAL_ALREADY_CLAIMED",
        "message": "이미 담당자가 있는 기사입니다.",
        "details": {"owner": {"userId": str(me), "name": "홍길동"}},
    }
    with database.transaction() as session:
        assert len(list(session.scalars(select(Deal)))) == 1


def test_내려간_기사도_맡을_수_있고_단계는_내려간_그대로다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    response = client.post(_url(make_signal(topic_type=TopicType.OPERATING)), headers=auth_headers)

    assert response.status_code == 201
    assert response.json()["data"]["tier"] == "lowered"
    assert response.json()["data"]["tierReason"] == "사후 기사: 운영/이용"


def test_없는_기사는_404다(client: TestClient, auth_headers: dict[str, str]):
    response = client.post(_url(ids.new_id()), headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SIGNAL_NOT_FOUND"


def test_토큰이_없으면_401이다(client: TestClient):
    response = client.post(_url(ids.new_id()))

    assert response.status_code == 401
