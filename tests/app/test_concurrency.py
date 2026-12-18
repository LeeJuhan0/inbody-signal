from collections.abc import Callable
from typing import Any
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

from fastapi.testclient import TestClient
from httpx2 import Response
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.enums import UserRole
from app.auth.models import RefreshToken, User
from app.deals.models import Deal, DealResult
from app.main import create_app
from app.signals.models import Signal, SignalAnalysis
from app.cases.models import SignalEval
from tests import database
from tests.app.conftest import TEST_PASSWORD
from tests.app.deals.test_claim_api import _headers_of

_BOUGHT = {"inbodyWon": False, "orgPurchased": "yes", "purchaseRoute": "bid", "bidNoticeNo": "R26BK00000001-000"}


async def _ping(session: AsyncSession) -> None:
    """엔진의 첫 연결 열기, 여러 이벤트 루프가 첫 연결을 동시에 열면 멈춘다"""
    await session.execute(text("SELECT 1"))


def _at_once(requests: list[Callable[[TestClient], Response]]) -> list[Response]:
    """요청마다 스레드와 클라이언트를 따로 두고 같은 순간에 보낸다"""
    database.call(_ping)
    barrier = Barrier(len(requests))

    def _send(request: Callable[[TestClient], Response]) -> Response:
        """모두 준비될 때까지 기다렸다가 요청"""
        client = TestClient(create_app())
        barrier.wait()
        return request(client)

    with ThreadPoolExecutor(len(requests)) as pool:
        return list(pool.map(_send, requests))


def _count(model: type) -> int:
    """표의 행 수"""
    with database.transaction() as session:
        return session.scalar(select(func.count()).select_from(model)) or 0


def _codes(responses: list[Response]) -> list[str]:
    """상태 코드와 오류 코드를 정렬한 목록"""
    return sorted(f"{r.status_code} {(r.json().get('error') or {}).get('code', '')}".strip() for r in responses)


def test_여러_담당자가_같은_기사를_동시에_맡으면_한_명만_된다(
    make_user: Callable[..., UUID], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()
    headers = [_headers_of(make_user(f"rep{number}")) for number in range(6)]

    responses = _at_once([lambda c, h=h: c.post(f"/api/signals/{signal_id}/claim", headers=h) for h in headers])

    assert _codes(responses) == ["201"] + ["409 SIGNAL_ALREADY_CLAIMED"] * 5
    assert _count(Deal) == 1


def test_같은_결과_기록을_동시에_두_번_보내면_하나만_반영된다(
    make_user: Callable[..., UUID], make_signal: Callable[..., UUID]
):
    owner_id = make_user()
    make_signal(owner_id=owner_id)
    with database.transaction() as session:
        deal_id = session.scalars(select(Deal.id)).one()
    body = {**_BOUGHT, "version": 1}

    responses = _at_once(
        [lambda c: c.post(f"/api/deals/{deal_id}/result", json=body, headers=_headers_of(owner_id))] * 4
    )

    assert _codes(responses) == ["200"] + ["409 VERSION_CONFLICT"] * 3
    assert (_count(DealResult), _count(SignalEval)) == (1, 1)


def test_같은_건을_읽고_동시에_고치면_먼저_온_것만_반영되고_나머지는_409다(
    make_user: Callable[..., UUID], make_signal: Callable[..., UUID]
):
    owner_id = make_user()
    make_signal(owner_id=owner_id)
    with database.transaction() as session:
        deal_id = session.scalars(select(Deal.id)).one()
    products = [f"체성분분석기 {number}대" for number in range(1, 5)]

    responses = _at_once(
        [
            lambda c, p=p: c.patch(
                f"/api/deals/{deal_id}", json={"version": 1, "targetProduct": p}, headers=_headers_of(owner_id)
            )
            for p in products
        ]
    )

    winner = next(r.json()["data"] for r in responses if r.status_code == 200)
    conflict = next(r.json()["error"] for r in responses if r.status_code == 409)
    assert _codes(responses) == ["200"] + ["409 VERSION_CONFLICT"] * 3
    assert (winner["version"], conflict["details"]) == (2, {"currentVersion": 2})
    with database.transaction() as session:
        assert session.scalars(select(Deal.target_product)).one() == winner["targetProduct"]


def test_관리자_둘이_같은_문의를_동시에_처리하면_먼저_온_것만_된다(
    client: TestClient, auth_headers: dict[str, str], make_user: Callable[..., UUID]
):
    admin_ids = [make_user("admin1"), make_user("admin2")]
    with database.transaction() as session:
        for user in session.scalars(select(User).where(User.id.in_(admin_ids))):
            user.role = UserRole.ADMIN
    body = {"type": "bug", "title": "링크가 열리지 않습니다", "content": "카드에서 링크를 누르면 빈 화면이 나옵니다."}
    inquiry_id = client.post("/api/inquiries", json=body, headers=auth_headers).json()["data"]["inquiryId"]
    url = f"/api/admin/inquiries/{inquiry_id}"

    responses = _at_once(
        [
            lambda c, a=admin_id, n=note: c.patch(
                url, json={"version": 1, "status": "answered", "adminNote": n}, headers=_headers_of(a)
            )
            for admin_id, note in zip(admin_ids, ("수정 배포함", "재현되지 않음"), strict=True)
        ]
    )

    winner = next(r.json()["data"] for r in responses if r.status_code == 200)
    assert _codes(responses) == ["200", "409 VERSION_CONFLICT"]
    assert client.get(url, headers=_headers_of(admin_ids[0])).json()["data"]["adminNote"] == winner["adminNote"]


def test_같은_Refresh로_동시에_재발급하면_한_번만_새_토큰이_나온다(
    client: TestClient, make_user: Callable[..., UUID]
):
    make_user()
    login = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})
    cookie = login.headers["set-cookie"].split(";")[0]

    responses = _at_once([lambda c: c.post("/api/auth/token/refresh", headers={"Cookie": cookie})] * 4)

    assert _codes(responses) == ["200"] + ["401 REFRESH_TOKEN_INVALID"] * 3
    assert _count(RefreshToken) == 2


def test_같은_기사_주소를_동시에_넣으면_한_건만_접수된다(
    auth_headers: dict[str, str],
    analysis: dict[str, Any],
):
    body = {"url": "https://news.example.com/articles/1"}

    responses = _at_once([lambda c: c.post("/api/signals", json=body, headers=auth_headers)] * 4)

    accepted = next(r.json()["data"]["signalId"] for r in responses if r.status_code == 202)
    assert _codes(responses) == ["202"] + ["409 SIGNAL_DUPLICATE"] * 3
    assert {r.json()["error"]["details"]["signalId"] for r in responses if r.status_code == 409} == {accepted}
    assert (_count(Signal), _count(SignalAnalysis)) == (1, 1)
