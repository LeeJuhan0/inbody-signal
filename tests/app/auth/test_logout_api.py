from collections.abc import Callable
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from tests.app.auth.conftest import TEST_PASSWORD

_URL = "/api/auth/logout"
_REFRESH_URL = "/api/auth/token/refresh"


def _cookie_header(refresh_token: str) -> dict[str, str]:
    """Refresh 쿠키를 싣는 요청 헤더"""
    return {"Cookie": f"refresh_token={refresh_token}"}


@pytest.fixture
def login_cookie(client: TestClient, make_user: Callable[..., UUID]) -> str:
    """로그인해서 받은 Refresh 쿠키 값"""
    make_user()
    response = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})
    return response.headers["set-cookie"].split(";")[0].split("=", 1)[1]


def test_로그아웃하면_204이고_그_Refresh로는_재발급되지_않는다(client: TestClient, login_cookie: str):
    response = client.post(_URL, headers=_cookie_header(login_cookie))

    refreshed = client.post(_REFRESH_URL, headers=_cookie_header(login_cookie))
    assert response.status_code == 204
    assert response.content == b""
    assert response.headers["X-Trace-Id"]
    assert refreshed.status_code == 401
    assert refreshed.json()["error"]["code"] == "REFRESH_TOKEN_INVALID"


def test_로그아웃하면_Refresh_쿠키를_지운다(client: TestClient, login_cookie: str):
    response = client.post(_URL, headers=_cookie_header(login_cookie))

    cookie = response.headers["set-cookie"]
    assert cookie.startswith('refresh_token="";')
    assert "Max-Age=0" in cookie
    assert "Path=/api/auth" in cookie


def test_쿠키가_없어도_204다(client: TestClient):
    response = client.post(_URL)

    assert response.status_code == 204


def test_이미_로그아웃한_Refresh로_다시_불러도_204다(client: TestClient, login_cookie: str):
    client.post(_URL, headers=_cookie_header(login_cookie))

    response = client.post(_URL, headers=_cookie_header(login_cookie))

    assert response.status_code == 204


def test_다른_기기의_Refresh는_로그아웃해도_살아_있다(client: TestClient, login_cookie: str):
    other = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})
    other_cookie = other.headers["set-cookie"].split(";")[0].split("=", 1)[1]

    client.post(_URL, headers=_cookie_header(login_cookie))

    assert client.post(_REFRESH_URL, headers=_cookie_header(other_cookie)).status_code == 200


def test_허용하지_않은_출처의_로그아웃은_403이고_Refresh가_그대로다(client: TestClient, login_cookie: str):
    response = client.post(_URL, headers={**_cookie_header(login_cookie), "Origin": "https://evil.test"})

    assert response.status_code == 403
    assert client.post(_REFRESH_URL, headers=_cookie_header(login_cookie)).status_code == 200
