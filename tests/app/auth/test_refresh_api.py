from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.auth.models import RefreshToken, User
from app.clients import postgres
from app.core import clock
from app.core.config import get_settings
from tests.app.auth.conftest import TEST_PASSWORD

_URL = "/api/auth/token/refresh"
_REFRESH_TOKEN_INVALID = {"code": "REFRESH_TOKEN_INVALID", "message": "다시 로그인해 주세요.", "details": None}


def _cookie_of(response) -> str:
    """응답이 심은 Refresh 쿠키 값"""
    return response.headers["set-cookie"].split(";")[0].split("=", 1)[1]


def _refresh(client: TestClient, refresh_token: str, origin: str | None = None):
    """Refresh 쿠키를 실어 재발급 요청"""
    headers = {"Cookie": f"refresh_token={refresh_token}"}
    if origin is not None:
        headers["Origin"] = origin
    return client.post(_URL, headers=headers)


def _live_token_count() -> int:
    """폐기되지 않은 Refresh 토큰 수"""
    with postgres.transaction() as session:
        return len(list(session.scalars(select(RefreshToken.id).where(RefreshToken.revoked_at.is_(None)))))


@pytest.fixture
def login_cookie(client: TestClient, make_user: Callable[..., UUID]) -> str:
    """로그인해서 받은 Refresh 쿠키 값"""
    make_user()
    return _cookie_of(client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD}))


def test_Refresh_쿠키로_새_Access_토큰을_받는다(client: TestClient, login_cookie: str):
    response = _refresh(client, login_cookie)

    data = response.json()["data"]
    claims = jwt.decode(data["accessToken"], get_settings().jwt_public_key, algorithms=["RS256"])
    with postgres.transaction() as session:
        user_id = session.scalars(select(User.id)).one()
    assert response.status_code == 200
    assert data["expiresIn"] == 900
    assert claims["sub"] == str(user_id)


def test_재발급하면_Refresh_쿠키가_새것으로_바뀌고_이전_것은_폐기된다(client: TestClient, login_cookie: str):
    response = _refresh(client, login_cookie)

    cookie = response.headers["set-cookie"]
    assert _cookie_of(response) != login_cookie
    assert "HttpOnly" in cookie
    assert "Path=/api/auth" in cookie
    assert _live_token_count() == 1
    assert _refresh(client, _cookie_of(response)).status_code == 200


def test_이미_교체된_Refresh가_다시_오면_그_사용자의_Refresh를_모두_폐기한다(client: TestClient, login_cookie: str):
    new_cookie = _cookie_of(_refresh(client, login_cookie))

    reused = _refresh(client, login_cookie)

    assert reused.status_code == 401
    assert reused.json()["error"] == _REFRESH_TOKEN_INVALID
    assert "set-cookie" not in reused.headers
    assert _live_token_count() == 0
    assert _refresh(client, new_cookie).status_code == 401


def test_Refresh_쿠키가_없으면_401이다(client: TestClient):
    response = client.post(_URL)

    assert response.status_code == 401
    assert response.json()["error"] == _REFRESH_TOKEN_INVALID


def test_모르는_Refresh_값이면_401이다(client: TestClient, login_cookie: str):
    response = _refresh(client, "unknown-token")

    assert response.status_code == 401
    assert _live_token_count() == 1


def test_만료된_Refresh면_401이다(client: TestClient, login_cookie: str):
    with postgres.transaction() as session:
        session.execute(update(RefreshToken).values(expires_at=clock.now_utc() - timedelta(seconds=1)))

    response = _refresh(client, login_cookie)

    assert response.status_code == 401
    assert response.json()["error"] == _REFRESH_TOKEN_INVALID


def test_중지된_계정이면_403이고_Refresh를_폐기한다(client: TestClient, login_cookie: str):
    with postgres.transaction() as session:
        session.execute(update(User).values(is_active=False))

    response = _refresh(client, login_cookie)

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_NOT_ALLOWED"
    assert _live_token_count() == 0


def test_허용한_출처의_요청은_재발급된다(client: TestClient, login_cookie: str):
    response = _refresh(client, login_cookie, origin="https://admin.signal.test")

    assert response.status_code == 200


def test_허용하지_않은_출처의_요청은_403이고_Refresh가_그대로다(client: TestClient, login_cookie: str):
    response = _refresh(client, login_cookie, origin="https://evil.test")

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert _refresh(client, login_cookie).status_code == 200
