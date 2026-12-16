import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.clients import postgres
from app.core.config import get_settings

_DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://signal:signal@localhost:5434/signal_test"


@pytest.fixture(scope="session", autouse=True)
def _use_test_database() -> Iterator[None]:
    """테스트용 PostgreSQL 을 비우고 마이그레이션을 끝까지 올린다"""
    os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", _DEFAULT_TEST_DATABASE_URL)
    get_settings.cache_clear()
    postgres.reset()
    with postgres.transaction() as session:
        session.execute(text("DROP SCHEMA public CASCADE"))
        session.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    yield
    postgres.reset()
    get_settings.cache_clear()
