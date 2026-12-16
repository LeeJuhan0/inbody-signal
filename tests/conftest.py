import os
from collections.abc import Iterator

import pytest

from app.clients import postgres
from app.core.config import get_settings

_DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://signal:signal@localhost:5434/signal_test"


@pytest.fixture(scope="session", autouse=True)
def _use_test_database() -> Iterator[None]:
    """테스트용 PostgreSQL 주소를 설정에 주입"""
    os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", _DEFAULT_TEST_DATABASE_URL)
    get_settings.cache_clear()
    postgres.reset()
    yield
    postgres.reset()
    get_settings.cache_clear()
