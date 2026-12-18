from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.enums import UserRole
from app.auth.models import User
from tests import database

_URL = "/api/auth/signup"
_BODY = {"loginId": "kim", "name": "김영업", "password": "signup-password-1"}


def test_가입하면_일반_계정이_생기고_바로_로그인할_수_있다(client: TestClient):
    response = client.post(_URL, json=_BODY)

    assert response.status_code == 201
    with database.transaction() as session:
        user = session.scalars(select(User)).one()
    assert response.json()["data"] == {"userId": str(user.id)}
    assert (user.name, user.role, user.is_active) == ("김영업", UserRole.MEMBER, True)
    login = client.post("/api/auth/login", json={"loginId": "kim", "password": _BODY["password"]})
    assert login.status_code == 200


def test_이미_쓰는_아이디로는_가입할_수_없다(client: TestClient):
    client.post(_URL, json=_BODY)

    response = client.post(_URL, json=_BODY | {"name": "다른 사람"})

    assert (response.status_code, response.json()["error"]["code"]) == (409, "LOGIN_ID_TAKEN")


def test_비밀번호가_8자보다_짧거나_이름이_비면_400이다(client: TestClient):
    short = client.post(_URL, json=_BODY | {"password": "short"})
    blank = client.post(_URL, json=_BODY | {"name": "   "})

    assert (short.status_code, blank.status_code) == (400, 400)
    with database.transaction() as session:
        assert session.scalars(select(User)).all() == []
