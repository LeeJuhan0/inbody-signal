import hmac
import time
import logging
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import utils
from app.auth import service as auth_service
from app.auth.exceptions import OriginNotAllowedError
from app.bids import service as bids_service
from app.clients import postgres
from app.core.config import get_settings
from app.core.exceptions import TokenExpiredError, UnauthorizedError
from app.feed import service as feed_service

_BEARER_PREFIX = "Bearer "

SignalIds = Annotated[list[UUID], Query(alias="signalIds", min_length=1, max_length=50)]

_logger = logging.getLogger(__name__)


async def get_session() -> AsyncIterator[AsyncSession]:
    """요청 하나에 트랜잭션 하나인 세션"""
    async with postgres.transaction() as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_session, scope="function")]


def get_trace_id(request: Request) -> str:
    """요청 단위 traceId 조회"""
    return request.state.trace_id


def verify_origin(origin: str | None = Header(default=None)) -> None:
    """쿠키로 식별하는 API의 Origin 검사"""
    if not utils.is_origin_allowed(origin, get_settings().allowed_origins):
        raise OriginNotAllowedError()

    return None


def verify_internal_token(x_internal_token: str | None = Header(default=None)) -> None:
    """적재 람다가 보내는 내부 토큰 검사"""
    expected = get_settings().internal_token

    if not expected or not hmac.compare_digest((x_internal_token or "").encode(), expected.encode()):
        raise UnauthorizedError()

    return None


def get_current_user_id(authorization: str | None = Header(default=None)) -> UUID:
    """Bearer Access 토큰 검증 후 사용자 id"""
    if authorization is None or not authorization.startswith(_BEARER_PREFIX):
        raise UnauthorizedError()

    try:
        return utils.read_access_token_subject(authorization.removeprefix(_BEARER_PREFIX), get_settings().jwt_public_key)
    except jwt.ExpiredSignatureError as error:
        raise TokenExpiredError() from error
    except (jwt.InvalidTokenError, ValueError) as error:
        raise UnauthorizedError() from error


async def get_admin_user_id(session: DbSession, user_id: UUID = Depends(get_current_user_id)) -> UUID:
    """관리자 권한 확인 후 사용자 id"""
    return await auth_service.ensure_admin(session, user_id)


async def analyze_signal(signal_id: UUID, published_at_known: bool) -> None:
    """응답 뒤에 기사 분석을 돌리고 성패 기록"""
    started = time.monotonic()
    try:
        async with postgres.transaction() as session:
            title, body, _, published_at = await feed_service.read_submitted(session, signal_id)
        values, chunks, vectors, extracted_date = await feed_service.extract(
            title, body, published_at if published_at_known else None
        )
        async with postgres.transaction() as session:
            await feed_service.save_analysis(
                session, signal_id, values, chunks, vectors, None if published_at_known else extracted_date
            )
            await bids_service.match_signals(session, await feed_service.list_match_inputs(session, signal_id))
            await feed_service.record_ingest(session, signal_id, int((time.monotonic() - started) * 1000), None)
    except Exception as error:
        _logger.exception("기사 분석 실패 signal_id=%s", signal_id)
        async with postgres.transaction() as session:
            await feed_service.fail_analysis(session, signal_id)
            await feed_service.record_ingest(session, signal_id, None, type(error).__name__)
