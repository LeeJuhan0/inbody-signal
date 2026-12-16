import getpass
import sys

import pytest
from fastapi.testclient import TestClient

from app.auth import service
from app.clients import postgres
from app.auth.exceptions import AccountInputError, LoginIdNotFoundError
from app.main import create_app
from scripts import reset_password

_OLD_PASSWORD = "correct-horse-battery"
_NEW_PASSWORD = "staple-battery-horse"


def _run(monkeypatch: pytest.MonkeyPatch, login_id: str, password: str = _NEW_PASSWORD) -> None:
    """명령줄 인자와 비밀번호 입력을 흉내 내 실행"""
    monkeypatch.setattr(sys, "argv", ["reset_password", login_id])
    monkeypatch.setattr(getpass, "getpass", lambda prompt: password)
    reset_password.main()


def _login(client: TestClient, password: str):
    """hong 계정으로 로그인 요청"""
    return client.post("/api/auth/login", json={"loginId": "hong", "password": password})


@pytest.fixture
def client() -> TestClient:
    """hong 계정이 있는 앱의 테스트 클라이언트"""
    with postgres.transaction() as session:
        service.create_account(session, "hong", "홍길동", _OLD_PASSWORD, False)
    return TestClient(create_app())


def test_바꾼_뒤에는_새_비밀번호로만_로그인된다(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    _run(monkeypatch, "hong")

    assert _login(client, _NEW_PASSWORD).status_code == 200
    assert _login(client, _OLD_PASSWORD).status_code == 401


def test_바꾸면_이미_로그인된_기기의_Refresh가_끊긴다(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    cookie = _login(client, _OLD_PASSWORD).headers["set-cookie"].split(";")[0]

    _run(monkeypatch, "hong")

    assert client.post("/api/auth/token/refresh", headers={"Cookie": cookie}).status_code == 401


def test_새_비밀번호를_화면에_찍지_않는다(
    monkeypatch: pytest.MonkeyPatch, client: TestClient, capsys: pytest.CaptureFixture[str]
):
    _run(monkeypatch, "hong")

    output = capsys.readouterr()
    assert _NEW_PASSWORD not in output.out + output.err


def test_없는_아이디면_바꾸지_않는다(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    with pytest.raises(LoginIdNotFoundError):
        _run(monkeypatch, "nobody")

    assert _login(client, _OLD_PASSWORD).status_code == 200


def test_짧은_비밀번호면_바꾸지_않는다(monkeypatch: pytest.MonkeyPatch, client: TestClient):
    with pytest.raises(AccountInputError) as raised:
        _run(monkeypatch, "hong", password="short")

    assert raised.value.details == {"field": "password"}
    assert _login(client, _OLD_PASSWORD).status_code == 200
