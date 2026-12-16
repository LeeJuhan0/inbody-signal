from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from app.auth import utils
from app.core import clock, ids
from app.core.config import get_settings
from tests.app.auth.conftest import TEST_PASSWORD

_URL = "/api/me"
_UNAUTHORIZED = {"code": "UNAUTHORIZED", "message": "로그인이 필요합니다.", "details": None}


def _token(user_id: UUID, age: timedelta = timedelta(0), private_key: str | None = None) -> str:
    """발급 시각과 서명 키를 고를 수 있는 Access 토큰"""
    key = private_key or get_settings().jwt_private_key
    return utils.issue_access_token(user_id, ids.new_id(), clock.now_utc() - age, key, "test")


def _get(client: TestClient, authorization: str | None):
    """Authorization 헤더를 실어 내 정보 요청"""
    return client.get(_URL, headers={"Authorization": authorization} if authorization else {})


def test_로그인해서_받은_Access_토큰으로_내_정보를_받는다(client: TestClient, make_user: Callable[..., UUID]):
    user_id = make_user()
    login = client.post("/api/auth/login", json={"loginId": "hong", "password": TEST_PASSWORD})

    response = _get(client, f"Bearer {login.json()['data']['accessToken']}")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "userId": str(user_id),
        "name": "홍길동",
        "email": None,
        "role": "member",
        "employeeNo": None,
        "department": None,
        "identities": [{"provider": "password"}],
    }


def test_응답에_로그인_아이디와_비밀번호_해시가_없다(client: TestClient, make_user: Callable[..., UUID]):
    response = _get(client, f"Bearer {_token(make_user())}")

    assert "hong" not in response.text
    assert "argon2" not in response.text


@pytest.mark.parametrize("authorization", [None, "Bearer not-a-jwt", "Basic aG9uZzpwdw==", "Bearer "])
def test_토큰이_없거나_형식이_틀리면_401이다(client: TestClient, authorization: str | None):
    response = _get(client, authorization)

    assert response.status_code == 401
    assert response.json()["error"] == _UNAUTHORIZED


def test_다른_키로_서명한_토큰이면_401이다(client: TestClient, make_user: Callable[..., UUID]):
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )

    response = _get(client, f"Bearer {_token(make_user(), private_key=other_key.decode())}")

    assert response.status_code == 401
    assert response.json()["error"] == _UNAUTHORIZED


def test_만료된_토큰이면_TOKEN_EXPIRED다(client: TestClient, make_user: Callable[..., UUID]):
    response = _get(client, f"Bearer {_token(make_user(), age=timedelta(minutes=16))}")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_만료_직전의_토큰은_통과한다(client: TestClient, make_user: Callable[..., UUID]):
    response = _get(client, f"Bearer {_token(make_user(), age=timedelta(minutes=14))}")

    assert response.status_code == 200


def test_없는_사용자의_토큰이면_401이다(client: TestClient):
    response = _get(client, f"Bearer {_token(ids.new_id())}")

    assert response.status_code == 401
    assert response.json()["error"] == _UNAUTHORIZED
