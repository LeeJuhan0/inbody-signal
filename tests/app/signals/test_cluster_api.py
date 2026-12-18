from collections.abc import Callable
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient

from app.core import ids
from sqlalchemy import select

from app.signals.enums import ClusterAction, TopicType
from app.signals.models import SignalClusterEdit
from tests import database

_FEED = "/api/signals"


def _merge(client: TestClient, headers: dict[str, str], signal_id: UUID, target_id: UUID) -> Any:
    """두 기사의 묶음 합치기 요청"""
    return client.post(f"/api/signals/{signal_id}/merge", json={"targetSignalId": str(target_id)}, headers=headers)


def _items(client: TestClient, headers: dict[str, str], tier: str = "now") -> list[dict[str, Any]]:
    """한 탭의 카드 목록"""
    return client.get(_FEED, params={"tier": tier}, headers=headers).json()["data"]["items"]


def test_묶은_기사는_피드에_카드_한_장으로_뜨고_나머지는_넘겨_볼_목록에_든다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    first = make_signal(title="개소 예정", published_days_ago=1)
    second = make_signal(title="개소 예정 다른 언론", published_days_ago=2)
    make_signal(title="다른 사건")

    response = _merge(client, auth_headers, second, first)

    assert response.status_code == 200
    assert [duplicate["signalId"] for duplicate in response.json()["data"]["duplicates"]] == [str(first)]
    feed = client.get(_FEED, headers=auth_headers).json()["data"]
    assert feed["counts"] == {"now": 2, "watch": 0, "lowered": 0}
    card = next(item for item in feed["items"] if item["duplicates"])
    assert len(feed["items"]) == 2
    assert {card["id"], card["duplicates"][0]["signalId"]} == {str(first), str(second)}
    assert set(card["duplicates"][0]) == {"signalId", "title", "publisher", "publishedAt"}


def test_묶음은_담당자가_있는_기사를_먼저_그다음_높은_단계의_기사를_카드로_보인다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    now, lowered = make_signal(title="지금"), make_signal(title="운영", topic_type=TopicType.OPERATING)
    _merge(client, auth_headers, lowered, now)

    assert [item["title"] for item in _items(client, auth_headers)] == ["지금"]
    assert _items(client, auth_headers, "lowered") == []

    claimed = make_signal(title="담당 중", owner_id=make_user("kim"))
    _merge(client, auth_headers, claimed, now)

    assert _items(client, auth_headers) == []
    assert [item["title"] for item in _items(client, auth_headers, "watch")] == ["담당 중"]


def test_묶음끼리_합치면_양쪽_기사가_모두_한_묶음이_된다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    a, b, c, d = (make_signal(title=title) for title in "가나다라")
    _merge(client, auth_headers, a, b)
    _merge(client, auth_headers, c, d)

    response = _merge(client, auth_headers, a, c)

    assert {duplicate["title"] for duplicate in response.json()["data"]["duplicates"]} == {"나", "다", "라"}
    assert len(_items(client, auth_headers)) == 1


def test_묶음에서_뺀_기사는_따로_뜨고_나머지는_그대로_묶여_있다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    a, b, c = (make_signal(title=title) for title in "가나다")
    _merge(client, auth_headers, a, b)
    _merge(client, auth_headers, c, b)

    response = client.post(f"/api/signals/{b}/split", headers=auth_headers)

    assert response.json()["data"] == {"signalId": str(b), "duplicates": []}
    cards = {item["title"]: [duplicate["title"] for duplicate in item["duplicates"]] for item in _items(client, auth_headers)}
    assert len(cards) == 2
    assert cards["나"] == []


def test_이미_같은_묶음이거나_혼자인_기사는_409이고_없는_기사는_404다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    a, b = make_signal(), make_signal()
    _merge(client, auth_headers, a, b)

    again = _merge(client, auth_headers, b, a)
    itself = _merge(client, auth_headers, a, a)
    alone = client.post(f"/api/signals/{make_signal()}/split", headers=auth_headers)
    missing = _merge(client, auth_headers, a, ids.new_id())

    assert (again.status_code, again.json()["error"]["code"]) == (409, "SIGNAL_ALREADY_CLUSTERED")
    assert itself.status_code == 409
    assert (alone.status_code, alone.json()["error"]["code"]) == (409, "SIGNAL_NOT_CLUSTERED")
    assert missing.status_code == 404


def test_로그인하지_않으면_묶거나_뺄_수_없다(client: TestClient, make_signal: Callable[..., UUID]):
    signal_id = make_signal()

    assert client.post(f"/api/signals/{signal_id}/merge", json={"targetSignalId": str(signal_id)}).status_code == 401
    assert client.post(f"/api/signals/{signal_id}/split").status_code == 401


def test_분석이_끝난_기사는_내용이_같은_앞선_기사와_자동으로_묶인다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]
):
    ids_ = [
        client.post(_FEED, json={"url": f"https://news.example.com/{n}"}, headers=auth_headers).json()["data"]["signalId"]
        for n in (1, 2)
    ]

    cards = _items(client, auth_headers, "watch")

    assert len(cards) == 1
    assert {cards[0]["id"], cards[0]["duplicates"][0]["signalId"]} == set(ids_)


def test_자동으로_묶인_것과_사람이_묶고_뺀_것을_누가_했는지와_함께_기록한다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any], make_signal: Callable[..., UUID]
):
    for n in (1, 2):
        client.post(_FEED, json={"url": f"https://news.example.com/{n}"}, headers=auth_headers)
    a, b = make_signal(), make_signal()
    _merge(client, auth_headers, a, b)
    client.post(f"/api/signals/{a}/split", headers=auth_headers)

    with database.transaction() as session:
        edits = [(edit.action, edit.signal_id, edit.user_id is None) for edit in session.scalars(select(SignalClusterEdit).order_by(SignalClusterEdit.id))]

    assert [(action, by_system) for action, _, by_system in edits] == [
        (ClusterAction.AUTO, True),
        (ClusterAction.MERGE, False),
        (ClusterAction.SPLIT, False),
    ]
    assert [signal_id for _, signal_id, _ in edits[1:]] == [a, a]
