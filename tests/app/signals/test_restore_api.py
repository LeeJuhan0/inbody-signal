from collections.abc import Callable
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.clients import postgres
from app.core import ids
from app.signals.enums import TopicType
from app.signals.models import SignalRestore


def _url(signal_id: UUID) -> str:
    """기사의 되돌리기 주소"""
    return f"/api/signals/{signal_id}/restore"


def test_무관으로_내려간_기사를_되돌리면_다시_판정한_단계가_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(topic_type=TopicType.OTHER, days_until_open=None)

    response = client.post(_url(signal_id), headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "signalId": str(signal_id),
        "tier": "watch",
        "tierReason": "기사에 시기 없음",
        "loweredReason": None,
    }


def test_되돌린_기사는_피드에서도_내려간_탭을_벗어난다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    client.post(_url(make_signal(topic_type=TopicType.OTHER)), headers=auth_headers)

    counts = client.get("/api/signals", headers=auth_headers).json()["data"]["counts"]

    assert counts == {"now": 1, "watch": 0, "lowered": 0}


def test_누가_되돌렸는지_기록한다(client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]):
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    me = UUID(jwt.decode(token, options={"verify_signature": False})["sub"])
    signal_id = make_signal(topic_type=TopicType.OTHER)

    client.post(_url(signal_id), headers=auth_headers)

    with postgres.transaction() as session:
        restore = session.scalars(select(SignalRestore)).one()
    assert (restore.signal_id, restore.restored_by_id) == (signal_id, me)
    assert restore.created_at is not None


def test_되돌려도_발행일_이전_공고가_있으면_이미_발주됨으로_다시_내려간다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(topic_type=TopicType.OTHER, ordered_notice_title="체성분분석기 구매")

    data = client.post(_url(signal_id), headers=auth_headers).json()["data"]

    assert data["tier"] == "lowered"
    assert data["loweredReason"] == "alreadyOrdered"


@pytest.mark.parametrize(
    "options",
    [
        {},
        {"topic_type": TopicType.OPERATING},
        {"ordered_notice_title": "체성분분석기 구매"},
    ],
)
def test_무관으로_내려간_기사가_아니면_409이고_기록하지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], options: dict
):
    response = client.post(_url(make_signal(**options)), headers=auth_headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SIGNAL_NOT_RESTORABLE"
    with postgres.transaction() as session:
        assert list(session.scalars(select(SignalRestore))) == []


def test_이미_되돌린_기사를_다시_되돌리면_409다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(topic_type=TopicType.OTHER)
    client.post(_url(signal_id), headers=auth_headers)

    response = client.post(_url(signal_id), headers=auth_headers)

    assert response.status_code == 409


def test_없는_기사는_404다(client: TestClient, auth_headers: dict[str, str]):
    response = client.post(_url(ids.new_id()), headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SIGNAL_NOT_FOUND"


def test_토큰이_없으면_401이다(client: TestClient):
    assert client.post(_url(ids.new_id())).status_code == 401
