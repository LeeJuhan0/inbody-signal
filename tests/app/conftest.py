from collections.abc import Callable
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.auth import utils
from app.auth.enums import IdentityProvider
from app.auth.models import User, UserIdentity
from app.clients import postgres
from app.core import clock, ids
from app.core.config import get_settings
from app.main import create_app

TEST_PASSWORD = "correct-horse-battery"


@pytest.fixture
def client() -> TestClient:
    """앱 전체를 붙인 테스트 클라이언트"""
    return TestClient(create_app())


@pytest.fixture
def make_user() -> Callable[..., UUID]:
    """비밀번호 로그인 수단이 있는 사용자를 만드는 함수"""

    def _make(login_id: str = "hong", is_active: bool = True) -> UUID:
        """사용자와 로그인 수단 저장"""
        with postgres.transaction() as session:
            user = User(name="홍길동", is_active=is_active)
            session.add(user)
            session.flush()
            session.add(
                UserIdentity(
                    user_id=user.id,
                    provider=IdentityProvider.PASSWORD,
                    subject=login_id,
                    password_hash=utils.hash_password(TEST_PASSWORD),
                )
            )
            return user.id

    return _make


@pytest.fixture
def auth_headers(make_user: Callable[..., UUID]) -> dict[str, str]:
    """방금 만든 사용자의 Access 토큰 헤더"""
    token = utils.issue_access_token(make_user(), ids.new_id(), clock.now_utc(), get_settings().jwt_private_key, "test")
    return {"Authorization": f"Bearer {token}"}
