import asyncio
import os
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from app.clients import postgres


@contextmanager
def transaction() -> Iterator[Session]:
    """테스트가 데이터를 준비하고 확인할 때 쓰는 동기 트랜잭션"""
    engine = create_engine(os.environ["DATABASE_URL"], poolclass=NullPool)
    with Session(engine, expire_on_commit=False) as session, session.begin():
        yield session


def call[T](function: Callable[..., Awaitable[T]], *arguments: object) -> T:
    """세션을 받는 비동기 함수를 앱의 트랜잭션 하나로 실행"""

    async def _run() -> T:
        """트랜잭션을 열고 함수 실행"""
        async with postgres.transaction() as session:
            return await function(session, *arguments)

    return asyncio.run(_run())
