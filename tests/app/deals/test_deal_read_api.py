from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.auth.enums import UserRole
from app.auth.models import User
from app.clients import postgres
from app.core import clock, ids
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.deals.models import Deal, DealResult
from tests.app.deals.test_claim_api import _headers_of, _user_id_of


def _deal_id_of(signal_id: UUID) -> UUID:
    """기사에 딸린 영업 건 id"""
    with postgres.transaction() as session:
        return session.scalars(select(Deal.id).where(Deal.signal_id == signal_id)).one()


def _set_deal(signal_id: UUID, **values: object) -> UUID:
    """영업 건의 칸을 바꾸고 id 돌려주기"""
    with postgres.transaction() as session:
        session.execute(update(Deal).where(Deal.signal_id == signal_id).values(**values))
    return _deal_id_of(signal_id)


def _close_with_amount(signal_id: UUID) -> UUID:
    """계약 금액이 든 결과로 종결"""
    deal_id = _set_deal(signal_id, stage=DealStage.CLOSED)
    with postgres.transaction() as session:
        session.add(
            DealResult(
                deal_id=deal_id,
                inbody_won=True,
                org_purchased=OrgPurchased.YES,
                purchase_route=PurchaseRoute.PRIVATE_CONTRACT,
                contract_amount_krw=12_000_000,
                note="수의계약",
            )
        )
    return deal_id


def test_담당자_본인은_상세에서_연락처를_본다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    signal_id = make_signal(owner_id=me)
    meeting_at = clock.now_utc() + timedelta(days=3)
    deal_id = _set_deal(
        signal_id,
        stage=DealStage.AWAITING_ORDER,
        target_product="체성분분석기 1대",
        meeting_at=meeting_at,
        contact_name="담당 주무관",
        contact_phone="063-000-0000",
    )

    response = client.get(f"/api/deals/{deal_id}", headers=auth_headers)

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["dealId"] == str(deal_id)
    assert data["signal"] == {
        "signalId": str(signal_id),
        "title": "치유의 숲 조성",
        "orgName": "예시시",
        "articleUrl": f"https://news.example.com/{signal_id}",
    }
    assert data["owner"] == {"userId": str(me), "name": "홍길동"}
    assert (data["targetProduct"], data["stage"]) == ("체성분분석기 1대", "awaitingOrder")
    assert data["meeting"]["scheduled"] is True
    assert data["contact"] == {"name": "담당 주무관", "email": None, "phone": "063-000-0000"}
    assert data["contactVisible"] is True
    assert data["result"] is None


def test_다른_담당자에게는_연락처와_계약_금액을_내리지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    signal_id = make_signal(owner_id=_user_id_of(auth_headers))
    _set_deal(signal_id, contact_name="담당 주무관", contact_email="contact@example.go.kr")
    deal_id = _close_with_amount(signal_id)

    response = client.get(f"/api/deals/{deal_id}", headers=_headers_of(make_user("kim")))

    data = response.json()["data"]
    assert (data["contact"], data["contactVisible"]) == (None, False)
    assert data["result"]["contractAmountKrw"] is None
    assert (data["result"]["inbodyWon"], data["result"]["purchaseRoute"]) == (True, "privateContract")


def test_관리자는_남의_건의_연락처와_계약_금액을_본다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    signal_id = make_signal(owner_id=_user_id_of(auth_headers))
    _set_deal(signal_id, contact_name="담당 주무관")
    deal_id = _close_with_amount(signal_id)
    admin_id = make_user("admin")
    with postgres.transaction() as session:
        session.execute(update(User).where(User.id == admin_id).values(role=UserRole.ADMIN))

    data = client.get(f"/api/deals/{deal_id}", headers=_headers_of(admin_id)).json()["data"]

    assert data["contact"]["name"] == "담당 주무관"
    assert data["contactVisible"] is True
    assert data["result"]["contractAmountKrw"] == 12_000_000


def test_연락처를_입력하지_않았으면_담당자에게도_null이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))

    data = client.get(f"/api/deals/{deal_id}", headers=auth_headers).json()["data"]

    assert (data["contact"], data["contactVisible"]) == (None, True)
    assert data["meeting"] == {"scheduled": False, "at": None}


def test_없는_영업_건은_404다(client: TestClient, auth_headers: dict[str, str]):
    response = client.get(f"/api/deals/{ids.new_id()}", headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DEAL_NOT_FOUND"


def test_토큰이_없으면_목록은_401이다(client: TestClient):
    assert client.get("/api/deals").status_code == 401


def test_목록은_기본으로_진행_중인_팀_전체_건을_최근_수정순으로_준다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    now = clock.now_utc()
    old = _set_deal(make_signal(owner_id=me), updated_at=now - timedelta(days=2))
    recent = _set_deal(make_signal(owner_id=make_user("kim")), updated_at=now - timedelta(days=1))
    _close_with_amount(make_signal(owner_id=me))

    data = client.get("/api/deals", headers=auth_headers).json()["data"]

    assert [item["dealId"] for item in data["items"]] == [str(recent), str(old)]
    assert data["page"] == {"page": 1, "size": 20, "totalItems": 2, "totalPages": 1}
    assert [item["contactVisible"] for item in data["items"]] == [False, True]


def test_목록을_내_건과_종결과_단계로_거른다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    mine = _set_deal(make_signal(owner_id=me), stage=DealStage.AWAITING_ORDER)
    _deal_id_of(make_signal(owner_id=make_user("kim")))
    closed = _close_with_amount(make_signal(owner_id=me))

    def _ids(**params: str) -> list[str]:
        """조건으로 조회한 영업 건 id 목록"""
        items = client.get("/api/deals", params=params, headers=auth_headers).json()["data"]["items"]
        return [item["dealId"] for item in items]

    assert _ids(owner="me") == [str(mine)]
    assert _ids(status="closed") == [str(closed)]
    assert len(_ids(status="all")) == 3
    assert _ids(stage="awaitingOrder") == [str(mine)]


def test_목록은_쪽_크기만큼_자르고_전체_수를_알린다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    for _ in range(3):
        make_signal(owner_id=me)

    data = client.get("/api/deals", params={"page": 2, "size": 2}, headers=auth_headers).json()["data"]

    assert len(data["items"]) == 1
    assert data["page"] == {"page": 2, "size": 2, "totalItems": 3, "totalPages": 2}


def test_목록의_잘못된_조건은_400이다(client: TestClient, auth_headers: dict[str, str]):
    for params in ({"owner": "team"}, {"stage": "won"}, {"status": "done"}, {"page": "0"}, {"size": "101"}):
        response = client.get("/api/deals", params=params, headers=auth_headers)

        assert response.status_code == 400, params
        assert response.json()["error"]["code"] == "INVALID_REQUEST"
