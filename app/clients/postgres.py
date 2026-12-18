from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.exceptions import DomainError


@lru_cache
def _engine() -> AsyncEngine:
    """PostgreSQL 비동기 엔진 전역 싱글턴"""
    settings = get_settings()

    if settings.database_pool_size == 0:
        return create_async_engine(settings.database_url, poolclass=NullPool)

    return create_async_engine(settings.database_url, pool_pre_ping=True, pool_size=settings.database_pool_size)


@lru_cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    """세션 팩토리 전역 싱글턴"""
    return async_sessionmaker(bind=_engine(), expire_on_commit=False)


@asynccontextmanager
async def transaction() -> AsyncIterator[AsyncSession]:
    """트랜잭션 하나 정상 종료 커밋 예외 롤백"""
    session = _session_factory()()
    try:
        yield session
        await session.commit()
    except DomainError as error:
        await _finish(session, error.keeps_changes)
        raise
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def _finish(session: AsyncSession, keeps_changes: bool) -> None:
    """도메인 예외 뒤 커밋 또는 롤백"""
    if keeps_changes:
        await session.commit()
        return None

    await session.rollback()
    return None


def reset() -> None:
    """엔진과 세션 팩토리 버림 설정 교체용"""
    _session_factory.cache_clear()
    _engine.cache_clear()
    return None
