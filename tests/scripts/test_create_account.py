import asyncio
import getpass
import sys

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.auth.enums import UserRole
from app.auth.exceptions import AccountInputError, LoginIdTakenError
from app.auth.models import User, UserIdentity
from app.main import create_app
from scripts import create_account
from tests import database

_PASSWORD = "correct-horse-battery"


def _run(monkeypatch: pytest.MonkeyPatch, *arguments: str, password: str = _PASSWORD) -> None:
    """명령줄 인자와 비밀번호 입력을 흉내 내 실행"""
    monkeypatch.setattr(sys, "argv", ["create_account", *arguments])
    monkeypatch.setattr(getpass, "getpass", lambda prompt: password)
    asyncio.run(create_account.main())


def _roles() -> list[UserRole]:
    """저장된 사용자 권한 목록"""
    with database.transaction() as session:
        return list(session.scalars(select(User.role)))


def test_만든_계정으로_로그인할_수_있다(monkeypatch: pytest.MonkeyPatch):
    _run(monkeypatch, "hong", "홍길동")

    response = TestClient(create_app()).post("/api/auth/login", json={"loginId": "hong", "password": _PASSWORD})

    assert response.status_code == 200
    assert _roles() == [UserRole.MEMBER]


def test_admin_옵션을_주면_관리자_권한으로_만든다(monkeypatch: pytest.MonkeyPatch):
    _run(monkeypatch, "hong", "홍길동", "--admin")

    assert _roles() == [UserRole.ADMIN]


def test_비밀번호는_원문이_아니라_해시로_저장하고_화면에_찍지_않는다(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    _run(monkeypatch, "hong", "홍길동")

    with database.transaction() as session:
        password_hash = session.scalars(select(UserIdentity.password_hash)).one()
    output = capsys.readouterr()
    assert password_hash.startswith("$argon2id$")
    assert _PASSWORD not in output.out + output.err


def test_이미_있는_아이디면_만들지_않는다(monkeypatch: pytest.MonkeyPatch):
    _run(monkeypatch, "hong", "홍길동")

    with pytest.raises(LoginIdTakenError):
        _run(monkeypatch, "hong", "김철수")

    assert len(_roles()) == 1


@pytest.mark.parametrize(
    ("login_id", "name", "password", "field"),
    [
        ("h" * 51, "홍길동", _PASSWORD, "loginId"),
        ("hong", "", _PASSWORD, "name"),
        ("hong", "홍길동", "short", "password"),
        ("hong", "홍길동", "p" * 129, "password"),
    ],
)
def test_길이_규칙을_어기면_만들지_않고_어긴_필드를_알린다(
    monkeypatch: pytest.MonkeyPatch, login_id: str, name: str, password: str, field: str
):
    with pytest.raises(AccountInputError) as raised:
        _run(monkeypatch, login_id, name, password=password)

    assert raised.value.details == {"field": field}
    assert _roles() == []
