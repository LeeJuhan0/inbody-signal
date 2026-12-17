from collections.abc import Callable
from uuid import UUID

import pytest
from sqlalchemy import update

from app.auth.enums import UserRole
from app.auth.models import User
from app.clients import postgres
from tests.app.deals.test_claim_api import _headers_of


@pytest.fixture
def admin_headers(make_user: Callable[..., UUID]) -> dict[str, str]:
    """관리자 사용자의 Access 토큰 헤더"""
    admin_id = make_user("admin")
    with postgres.transaction() as session:
        session.execute(update(User).where(User.id == admin_id).values(role=UserRole.ADMIN, name="운영자"))
    return _headers_of(admin_id)
