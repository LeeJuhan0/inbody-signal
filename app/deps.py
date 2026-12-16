from fastapi import Header, Request

from app.auth import utils
from app.auth.exceptions import OriginNotAllowedError
from app.core.config import get_settings


def get_trace_id(request: Request) -> str:
    """요청 단위 traceId 조회"""
    return request.state.trace_id


def verify_origin(origin: str | None = Header(default=None)) -> None:
    """쿠키로 식별하는 API의 Origin 검사"""
    if not utils.is_origin_allowed(origin, get_settings().allowed_origins):
        raise OriginNotAllowedError()
    return None
