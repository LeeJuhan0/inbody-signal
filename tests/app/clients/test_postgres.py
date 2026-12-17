import asyncio
from collections.abc import Iterator

import pytest
from sqlalchemy import text

from app.clients import postgres
from app.core.exceptions import DomainError
from tests import database


@pytest.fixture
def _checks_table() -> Iterator[None]:
    """커밋 여부를 볼 임시 표"""
    with database.transaction() as session:
        session.execute(text("CREATE TABLE IF NOT EXISTS transaction_checks (id integer)"))
        session.execute(text("TRUNCATE transaction_checks"))
    yield
    with database.transaction() as session:
        session.execute(text("DROP TABLE transaction_checks"))


def _count() -> int:
    """다른 트랜잭션에서 본 행 수"""
    with database.transaction() as session:
        return session.execute(text("SELECT count(*) FROM transaction_checks")).scalar_one()


async def _insert_then(error: Exception | None) -> None:
    """앱의 트랜잭션에서 한 행을 쓰고 예외가 있으면 올린다"""
    async with postgres.transaction() as session:
        await session.execute(text("INSERT INTO transaction_checks VALUES (1)"))
        if error is not None:
            raise error


def test_블록을_정상으로_벗어나면_커밋한다(_checks_table: None):
    asyncio.run(_insert_then(None))

    assert _count() == 1


def test_블록에서_예외가_나면_롤백하고_예외를_그대로_올린다(_checks_table: None):
    with pytest.raises(RuntimeError):
        asyncio.run(_insert_then(RuntimeError("중단")))

    assert _count() == 0


class _KeptError(DomainError):
    """쓰기를 남기는 예외 견본"""

    keeps_changes = True

    def __init__(self):
        super().__init__(status_code=401, code="KEPT", message="남긴다")


def test_도메인_예외가_나면_롤백하고_예외를_그대로_올린다(_checks_table: None):
    with pytest.raises(DomainError):
        asyncio.run(_insert_then(DomainError(status_code=409, code="CONFLICT", message="충돌")))

    assert _count() == 0


def test_쓰기를_남기는_예외가_나면_커밋하고_예외를_그대로_올린다(_checks_table: None):
    with pytest.raises(_KeptError):
        asyncio.run(_insert_then(_KeptError()))

    assert _count() == 1
