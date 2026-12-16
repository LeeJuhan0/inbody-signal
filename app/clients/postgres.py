from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.core.exceptions import DomainError


@lru_cache
def _engine() -> Engine:
    """PostgreSQL 엔진 전역 싱글턴"""
    return create_engine(get_settings().database_url, pool_pre_ping=True)


@lru_cache
def _session_factory() -> sessionmaker[Session]:
    """세션 팩토리 전역 싱글턴"""
    return sessionmaker(bind=_engine(), expire_on_commit=False)


@contextmanager
def transaction() -> Iterator[Session]:
    """트랜잭션 하나 정상 종료 커밋 예외 롤백"""
    session = _session_factory()()
    try:
        yield session
        session.commit()
    except DomainError as error:
        _finish(session, error.keeps_changes)
        raise
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def _finish(session: Session, keeps_changes: bool) -> None:
    """도메인 예외 뒤 커밋 또는 롤백"""
    if keeps_changes:
        session.commit()
        return None
    session.rollback()
    return None


def reset() -> None:
    """엔진과 세션 팩토리 버림 설정 교체용"""
    if _engine.cache_info().currsize:
        _engine().dispose()
    _session_factory.cache_clear()
    _engine.cache_clear()
    return None
