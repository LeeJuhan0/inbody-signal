from collections.abc import Callable
from uuid import UUID

from fastapi.testclient import TestClient

from app.core import ids
from app.deals.enums import DealStage
from tests.app.deals.test_claim_api import _headers_of, _user_id_of
from tests.app.deals.test_deal_read_api import _close_with_amount, _set_deal


def test_다른_담당자의_프로필에서_건수와_담당_기사를_본다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    kim = make_user("kim")
    open_signal = make_signal(owner_id=kim)
    deal_id = _set_deal(open_signal, stage=DealStage.MEETING)
    _close_with_amount(make_signal(owner_id=kim))
    make_signal(owner_id=_user_id_of(auth_headers))

    response = client.get(f"/api/users/{kim}", params={"size": 1, "page": 2}, headers=auth_headers)

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["user"] == {"userId": str(kim), "name": "홍길동"}
    assert data["stats"] == {"total": 2, "inProgress": 1, "won": 1}
    assert data["page"] == {"page": 2, "size": 1, "totalItems": 2, "totalPages": 2}
    assert data["items"] == [
        {
            "signalId": str(open_signal),
            "dealId": str(deal_id),
            "title": "치유의 숲 조성",
            "orgName": "예시시",
            "facilityType": "healingForest",
            "stage": "meeting",
        }
    ]
    assert "email" not in response.text


def test_담당한_기사가_없으면_빈_목록이다(client: TestClient, auth_headers: dict[str, str]):
    data = client.get(f"/api/users/{_user_id_of(auth_headers)}", headers=auth_headers).json()["data"]

    assert data["stats"] == {"total": 0, "inProgress": 0, "won": 0}
    assert data["items"] == []


def test_없는_사용자는_404이고_토큰이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    missing = client.get(f"/api/users/{ids.new_id()}", headers=auth_headers)

    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "USER_NOT_FOUND")
    assert client.get(f"/api/users/{ids.new_id()}").status_code == 401
    assert client.get(f"/api/users/{ids.new_id()}", params={"size": 0}, headers=auth_headers).status_code == 400


def test_지워진_사용자의_토큰으로_부르면_404다(client: TestClient):
    response = client.get("/api/deals", headers=_headers_of(ids.new_id()))

    assert (response.status_code, response.json()["error"]["code"]) == (404, "USER_NOT_FOUND")
