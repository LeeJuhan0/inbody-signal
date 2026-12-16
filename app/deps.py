from uuid import UUID

import jwt
from fastapi import Header, Request

from app.auth import utils
from app.auth.exceptions import OriginNotAllowedError
from app.core.config import get_settings
from app.core.exceptions import TokenExpiredError, UnauthorizedError

_BEARER_PREFIX = "Bearer "


def get_trace_id(request: Request) -> str:
    """요청 단위 traceId 조회"""
    return request.state.trace_id


def verify_origin(origin: str | None = Header(default=None)) -> None:
    """쿠키로 식별하는 API의 Origin 검사"""
    if not utils.is_origin_allowed(origin, get_settings().allowed_origins):
        raise OriginNotAllowedError()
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
