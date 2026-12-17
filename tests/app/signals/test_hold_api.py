from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient

from app.signals.enums import TopicType


def _hold(client: TestClient, headers: dict[str, str], signal_id: UUID) -> Any:
    """기사 보류 요청"""
    return client.post(f"/api/signals/{signal_id}/hold", headers=headers)


def _counts(client: TestClient, headers: dict[str, str]) -> dict[str, int]:
    """피드의 탭별 건수"""
    return client.get("/api/signals", headers=headers).json()["data"]["counts"]


def test_지금_연락의_기사를_보류하면_보류_탭으로_가고_누가_했는지_보인다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()

    response = _hold(client, auth_headers, signal_id)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "signalId": str(signal_id),
        "tier": "lowered",
        "tierReason": "담당자 보류: 홍길동",
        "loweredReason": "held",
    }
    assert _counts(client, auth_headers) == {"now": 0, "watch": 0, "lowered": 1}


def test_보류한_기사를_다시_올리면_원래_판정으로_돌아간다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()
    _hold(client, auth_headers, signal_id)

    response = client.post(f"/api/signals/{signal_id}/restore", headers=auth_headers)

    assert (response.status_code, response.json()["data"]["tier"]) == (200, "now")
    assert _counts(client, auth_headers) == {"now": 1, "watch": 0, "lowered": 0}


def test_이미_보류_탭에_있는_기사는_409이고_로그인이_없으면_401이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    held, operating = make_signal(), make_signal(topic_type=TopicType.OPERATING)
    _hold(client, auth_headers, held)

    again, lowered = _hold(client, auth_headers, held), _hold(client, auth_headers, operating)

    assert (again.status_code, again.json()["error"]["code"]) == (409, "SIGNAL_ALREADY_IN_TIER")
    assert lowered.status_code == 409
    assert client.post(f"/api/signals/{held}/hold").status_code == 401


def test_묶음의_한_기사를_보류하면_묶음_전체가_보류_탭으로_간다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    first, second = make_signal(), make_signal()
    client.post(f"/api/signals/{first}/merge", json={"targetSignalId": str(second)}, headers=auth_headers)

    _hold(client, auth_headers, first)

    assert _counts(client, auth_headers) == {"now": 0, "watch": 0, "lowered": 1}


def test_지켜보기나_보류의_기사를_지금_연락으로_올리고_되돌릴_수_있다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    watch, operating = make_signal(days_until_open=None), make_signal(topic_type=TopicType.OPERATING)

    responses = [client.post(f"/api/signals/{signal_id}/promote", headers=auth_headers) for signal_id in (watch, operating)]

    assert responses[0].json()["data"] == {
        "signalId": str(watch),
        "tier": "now",
        "tierReason": "담당자가 올림: 홍길동",
        "loweredReason": None,
    }
    assert _counts(client, auth_headers) == {"now": 2, "watch": 0, "lowered": 0}
    card = client.get(f"/api/signals/{watch}", headers=auth_headers).json()["data"]
    assert card["overridden"] is True
    again = client.post(f"/api/signals/{watch}/promote", headers=auth_headers)
    assert (again.status_code, again.json()["error"]["code"]) == (409, "SIGNAL_ALREADY_IN_TIER")

    for signal_id in (watch, operating):
        client.post(f"/api/signals/{signal_id}/restore", headers=auth_headers)

    assert _counts(client, auth_headers) == {"now": 0, "watch": 1, "lowered": 1}


def test_올린_기사를_보류하면_보류가_올리기를_대신한다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(days_until_open=None)
    client.post(f"/api/signals/{signal_id}/promote", headers=auth_headers)

    response = _hold(client, auth_headers, signal_id)

    assert response.json()["data"]["loweredReason"] == "held"
    assert _counts(client, auth_headers) == {"now": 0, "watch": 0, "lowered": 1}
