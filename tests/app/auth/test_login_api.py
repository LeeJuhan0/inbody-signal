from collections.abc import Callable
from uuid import UUID

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth import utils
from app.auth.models import RefreshToken
from app.clients import postgres
from app.core.config import get_settings
from tests.app.auth.conftest import TEST_PASSWORD

_INVALID_CREDENTIALS = {
    "code": "INVALID_CREDENTIALS",
    "message": "아이디 또는 비밀번호가 올바르지 않습니다.",
    "details": None,
}


def _saved_token_hashes() -> list[str]:
    """저장된 Refresh 토큰 해시 목록"""
    with postgres.transaction() as session:
        return list(session.scalars(select(RefreshToken.token_hash)))


def test_맞는_아이디와_비밀번호면_Access_토큰을_본문으로_받는다(client: TestClient, make_user: Callable[..., UUID]):
    user_id = make_user()

    response = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})

    data = response.json()["data"]
    claims = jwt.decode(data["accessToken"], get_settings().jwt_public_key, algorithms=["RS256"])
    assert response.status_code == 200
    assert data["expiresIn"] == 900
    assert claims["sub"] == str(user_id)
    assert response.json()["traceId"] == response.headers["X-Trace-Id"]


def test_로그인하면_Refresh_토큰을_스크립트가_못_읽는_쿠키로_받는다(client: TestClient, make_user: Callable[..., UUID]):
    make_user()

    response = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})

    cookie = response.headers["set-cookie"]
    assert cookie.startswith("refresh_token=")
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=strict" in cookie
    assert "Path=/api/auth" in cookie
    assert "Max-Age=1209600" in cookie


def test_Refresh_토큰은_원문이_아니라_해시로_저장된다(client: TestClient, make_user: Callable[..., UUID]):
    make_user()

    response = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})

    refresh_token = response.cookies.get("refresh_token") or response.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    assert _saved_token_hashes() == [utils.hash_refresh_token(refresh_token)]


def test_비밀번호가_틀리면_401이고_토큰을_만들지_않는다(client: TestClient, make_user: Callable[..., UUID]):
    make_user()

    response = client.post("/api/auth/login", json={"loginId": "hong", "password": "wrong-horse-battery"})

    assert response.status_code == 401
    assert response.json()["error"] == _INVALID_CREDENTIALS
    assert "set-cookie" not in response.headers
    assert _saved_token_hashes() == []


def test_없는_아이디도_비밀번호가_틀린_것과_같은_응답을_받는다(client: TestClient):
    request_body = {"loginId": "nobody", "password": TEST_PASSWORD}

    response = client.post("/api/auth/login", json=request_body)

    assert response.status_code == 401
    assert response.json()["error"] == _INVALID_CREDENTIALS


def test_사용이_중지된_계정은_403이고_토큰을_만들지_않는다(client: TestClient, make_user: Callable[..., UUID]):
    make_user(is_active=False)

    response = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_NOT_ALLOWED"
    assert _saved_token_hashes() == []


def test_비밀번호가_8자보다_짧으면_400이고_입력값을_돌려주지_않는다(client: TestClient):
    request_body = {"loginId": "hong", "password": "short"}

    response = client.post("/api/auth/login", json=request_body)

    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"field": "password"}
    assert "short" not in response.text
