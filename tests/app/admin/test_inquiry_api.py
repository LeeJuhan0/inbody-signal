from collections.abc import Callable
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.auth.enums import UserRole
from app.auth.models import User
from app.clients import postgres
from app.core import ids
from tests.app.deals.test_claim_api import _headers_of, _user_id_of


@pytest.fixture
def admin_headers(make_user: Callable[..., UUID]) -> dict[str, str]:
    """관리자 사용자의 Access 토큰 헤더"""
    admin_id = make_user("admin")
    with postgres.transaction() as session:
        session.execute(update(User).where(User.id == admin_id).values(role=UserRole.ADMIN, name="운영자"))
    return _headers_of(admin_id)


def _ask(client: TestClient, headers: dict[str, str], title: str = "링크가 열리지 않습니다", kind: str = "bug") -> str:
    """담당자가 문의를 남기고 id 돌려주기"""
    body = {"type": kind, "title": title, "content": "카드에서 링크를 누르면 빈 화면이 나옵니다."}
    return client.post("/api/inquiries", json=body, headers=headers).json()["data"]["inquiryId"]


def test_관리자가_아니면_403이고_토큰이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    response = client.get("/api/admin/inquiries", headers=auth_headers)

    assert (response.status_code, response.json()["error"]["code"]) == (403, "ADMIN_ONLY")
    assert client.get("/api/admin/inquiries").status_code == 401
    assert client.patch(f"/api/admin/inquiries/{ids.new_id()}", json={"status": "answered"}, headers=auth_headers).status_code == 403


def test_문의함은_열린_문의를_최신순으로_주고_내용은_싣지_않는다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    first = _ask(client, auth_headers, "첫 문의")
    second = _ask(client, auth_headers, "둘째 문의", "suggestion")
    answered = _ask(client, auth_headers, "끝난 문의")
    client.patch(f"/api/admin/inquiries/{answered}", json={"status": "answered"}, headers=admin_headers)

    response = client.get("/api/admin/inquiries", headers=admin_headers)

    data = response.json()["data"]
    assert response.status_code == 200
    assert [item["inquiryId"] for item in data["items"]] == [second, first]
    assert data["items"][0] == {
        "inquiryId": second,
        "type": "suggestion",
        "title": "둘째 문의",
        "authorName": "홍길동",
        "createdAt": data["items"][0]["createdAt"],
        "status": "open",
    }
    assert data["page"] == {"page": 1, "size": 20, "totalItems": 2, "totalPages": 1}
    assert "빈 화면" not in response.text

    def _ids(**params: str) -> list[str]:
        """조건으로 조회한 문의 id 목록"""
        items = client.get("/api/admin/inquiries", params=params, headers=admin_headers).json()["data"]["items"]
        return [item["inquiryId"] for item in items]

    assert _ids(status="answered") == [answered]
    assert len(_ids(status="all")) == 3
    assert _ids(type="suggestion") == [second]
    assert client.get("/api/admin/inquiries", params={"status": "done"}, headers=admin_headers).status_code == 400


def test_처리로_바꾸면_처리한_관리자와_시각이_남고_되돌리면_지워진다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    inquiry_id = _ask(client, auth_headers)
    url = f"/api/admin/inquiries/{inquiry_id}"

    answered = client.patch(url, json={"status": "answered", "adminNote": "고쳤다."}, headers=admin_headers).json()["data"]
    detail = client.get(url, headers=admin_headers).json()["data"]
    reopened = client.patch(url, json={"status": "open"}, headers=admin_headers).json()["data"]
    cleared = client.patch(url, json={"adminNote": None}, headers=admin_headers).json()["data"]

    assert (answered["status"], answered["adminNote"]) == ("answered", "고쳤다.")
    assert answered["answeredBy"]["name"] == "운영자"
    assert answered["answeredAt"] is not None
    assert detail == answered
    assert detail["author"] == {"userId": str(_user_id_of(auth_headers)), "name": "홍길동"}
    assert detail["content"] == "카드에서 링크를 누르면 빈 화면이 나옵니다."
    assert (reopened["status"], reopened["answeredAt"], reopened["answeredBy"]) == ("open", None, None)
    assert reopened["adminNote"] == "고쳤다."
    assert cleared["adminNote"] is None


def test_같은_상태를_다시_보내면_처리_기록이_바뀌지_않는다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    url = f"/api/admin/inquiries/{_ask(client, auth_headers)}"
    first = client.patch(url, json={"status": "answered"}, headers=admin_headers).json()["data"]

    second = client.patch(url, json={"status": "answered"}, headers=admin_headers).json()["data"]

    assert second["answeredAt"] == first["answeredAt"]


def test_바꿀_키가_없거나_값이_잘못되면_400이고_없는_문의는_404다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    url = f"/api/admin/inquiries/{_ask(client, auth_headers)}"

    for body in ({}, {"status": "closed"}, {"adminNote": "가" * 1001}):
        response = client.patch(url, json=body, headers=admin_headers)
        assert (response.status_code, response.json()["error"]["code"]) == (400, "INVALID_REQUEST"), body
    missing = f"/api/admin/inquiries/{ids.new_id()}"
    assert client.get(missing, headers=admin_headers).json()["error"]["code"] == "INQUIRY_NOT_FOUND"
    assert client.patch(missing, json={"status": "answered"}, headers=admin_headers).status_code == 404
