import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import text

from app.clients import postgres
from app.core.config import get_settings
from app.core.orm import Base
from tests import database

_DEFAULT_TEST_DATABASE_URL = "postgresql+psycopg://signal:signal@localhost:5434/signal_test"


def _generate_key_pair() -> tuple[str, str]:
    """테스트 실행마다 새로 만드는 RSA 키 쌍"""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    public_pem = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return private_pem.decode(), public_pem.decode()


@pytest.fixture(scope="session", autouse=True)
def _use_test_database() -> Iterator[None]:
    """테스트용 PostgreSQL 을 비우고 마이그레이션을 끝까지 올린다"""
    os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", _DEFAULT_TEST_DATABASE_URL)
    os.environ["JWT_PRIVATE_KEY"], os.environ["JWT_PUBLIC_KEY"] = _generate_key_pair()
    os.environ["JWT_KEY_ID"] = "test"
    os.environ["DATABASE_POOL_SIZE"] = "0"
    os.environ["ALLOWED_ORIGINS"] = "https://signal.test, https://admin.signal.test"
    get_settings.cache_clear()
    postgres.reset()
    with database.transaction() as session:
        session.execute(text("DROP SCHEMA public CASCADE"))
        session.execute(text("CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")
    yield
    postgres.reset()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def _clean_tables() -> Iterator[None]:
    """테스트가 끝나면 엔티티 표를 모두 비운다"""
    yield
    names = ", ".join(table.name for table in Base.metadata.sorted_tables)
    if names:
        with database.transaction() as session:
            session.execute(text(f"TRUNCATE {names} CASCADE"))
