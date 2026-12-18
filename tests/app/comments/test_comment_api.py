from collections.abc import Callable
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import ids
from tests.app.deals.test_claim_api import _headers_of


def _url(signal_id: UUID) -> str:
    """기사의 댓글 주소"""
    return f"/api/signals/{signal_id}/comments"


def _user_id_of(auth_headers: dict[str, str]) -> UUID:
    """토큰 헤더에 든 사용자 id"""
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    return UUID(jwt.decode(token, options={"verify_signature": False})["sub"])


def test_댓글을_등록하면_201이고_목록_항목과_같은_모양이_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    response = client.post(_url(make_signal()), json={"content": "  이달 안에 정해질 듯합니다.  "}, headers=auth_headers)

    data = response.json()["data"]
    assert response.status_code == 201
    assert UUID(data["commentId"])
    assert data["author"] == {"userId": str(_user_id_of(auth_headers)), "name": "홍길동"}
    assert data["content"] == "이달 안에 정해질 듯합니다."
    assert data["createdAt"].endswith("Z")
    assert data["mine"] is True


def test_댓글_목록은_오래된_순이고_내_댓글만_mine이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    signal_id = make_signal(comment_author_ids=(make_user(login_id="kim"),))
    client.post(_url(signal_id), json={"content": "두 번째"}, headers=auth_headers)

    data = client.get(_url(signal_id), headers=auth_headers).json()["data"]

    assert [(item["content"], item["mine"]) for item in data["items"]] == [("확인했습니다", False), ("두 번째", True)]
    assert data["page"] == {"page": 1, "size": 20, "totalItems": 2, "totalPages": 1}


def test_댓글_목록을_페이지로_나눠_받는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()
    for content in ("하나", "둘", "셋"):
        client.post(_url(signal_id), json={"content": content}, headers=auth_headers)

    data = client.get(_url(signal_id), params={"page": 2, "size": 2}, headers=auth_headers).json()["data"]

    assert [item["content"] for item in data["items"]] == ["셋"]
    assert data["page"] == {"page": 2, "size": 2, "totalItems": 3, "totalPages": 2}


def test_다른_기사의_댓글은_목록에_없다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    client.post(_url(make_signal(title="다른 기사")), json={"content": "다른 기사 댓글"}, headers=auth_headers)

    data = client.get(_url(make_signal()), headers=auth_headers).json()["data"]

    assert data["items"] == []


@pytest.mark.parametrize("content", ["", "   ", "가" * 1001])
def test_빈_댓글이나_천_자를_넘는_댓글은_400이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], content: str
):
    signal_id = make_signal()

    response = client.post(_url(signal_id), json={"content": content}, headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"field": "content"}
    assert client.get(_url(signal_id), headers=auth_headers).json()["data"]["items"] == []


def test_천_자_댓글은_등록된다(client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]):
    response = client.post(_url(make_signal()), json={"content": "가" * 1000}, headers=auth_headers)

    assert response.status_code == 201


@pytest.mark.parametrize("method", ["get", "post"])
def test_없는_기사의_댓글은_404다(client: TestClient, auth_headers: dict[str, str], method: str):
    response = client.request(method, _url(ids.new_id()), json={"content": "댓글"}, headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SIGNAL_NOT_FOUND"


def test_id_형식이_틀리면_400이다(client: TestClient, auth_headers: dict[str, str]):
    response = client.get("/api/signals/214/comments", headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"


def test_본인_댓글을_지우면_204이고_목록에서_사라진다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()
    comment_id = client.post(_url(signal_id), json={"content": "지울 댓글"}, headers=auth_headers).json()["data"]["commentId"]

    response = client.delete(f"/api/comments/{comment_id}", headers=auth_headers)

    assert response.status_code == 204
    assert client.get(_url(signal_id), headers=auth_headers).json()["data"]["items"] == []
    assert client.delete(f"/api/comments/{comment_id}", headers=auth_headers).json()["error"]["code"] == "COMMENT_NOT_FOUND"


def test_남의_댓글은_지울_수_없다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    signal_id = make_signal(comment_author_ids=(make_user(login_id="kim"),))
    comment_id = client.get(_url(signal_id), headers=auth_headers).json()["data"]["items"][0]["commentId"]

    response = client.delete(f"/api/comments/{comment_id}", headers=auth_headers)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert len(client.get(_url(signal_id), headers=auth_headers).json()["data"]["items"]) == 1


@pytest.mark.parametrize(("method", "path"), [("get", "/api/signals/{id}/comments"), ("post", "/api/signals/{id}/comments"), ("delete", "/api/comments/{id}")])
def test_토큰이_없으면_401이다(client: TestClient, method: str, path: str):
    response = client.request(method, path.format(id=ids.new_id()), json={"content": "댓글"})

    assert response.status_code == 401


def test_한_사용자가_1분에_댓글을_20개_넘게_달면_429이고_다른_사용자는_달_수_있다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    url = f"/api/signals/{make_signal()}/comments"
    for _ in range(20):
        client.post(url, json={"content": "확인했습니다"}, headers=auth_headers)

    limited = client.post(url, json={"content": "확인했습니다"}, headers=auth_headers)
    other = client.post(url, json={"content": "확인했습니다"}, headers=_headers_of(make_user("kim")))

    assert (limited.status_code, limited.json()["error"]["code"]) == (429, "RATE_LIMITED")
    assert limited.headers["Retry-After"] == "60"
    assert other.status_code == 201


def test_기사별_댓글_수는_없으면_0이고_요청한_순서로_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    author = make_user(login_id="kim")
    commented = make_signal(comment_author_ids=(author, author))
    quiet = make_signal()

    params = {"signalIds": [str(quiet), str(commented)]}
    response = client.get("/api/comments/counts", params=params, headers=auth_headers)

    assert response.json()["data"]["items"] == [
        {"signalId": str(quiet), "count": 0},
        {"signalId": str(commented), "count": 2},
    ]
    assert client.get("/api/comments/counts", headers=auth_headers).status_code == 400
    assert client.get("/api/comments/counts", params=params).status_code == 401
