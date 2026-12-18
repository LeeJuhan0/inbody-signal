import logging
from collections.abc import Mapping

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import DomainError
from app.core.schemas import ErrorOut, ErrorResponse

_logger = logging.getLogger(__name__)

_DEFAULT_ERRORS = {
    status.HTTP_404_NOT_FOUND: ("NOT_FOUND", "요청한 경로를 찾을 수 없습니다."),
    status.HTTP_405_METHOD_NOT_ALLOWED: ("METHOD_NOT_ALLOWED", "허용되지 않은 메서드입니다."),
}
_FALLBACK_ERROR = ("INTERNAL_ERROR", "요청을 처리하지 못했습니다.")


def register(app: FastAPI) -> None:
    """전역 예외 핸들러 앱 등록"""
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_error)
    app.add_exception_handler(Exception, _handle_unexpected_error)
    return None


def _error_response(
    request: Request, status_code: int, error: ErrorOut, headers: Mapping[str, str] | None = None
) -> JSONResponse:
    """실패 봉투 JSON 응답 조립"""
    trace_id = getattr(request.state, "trace_id", "")
    body = ErrorResponse(trace_id=trace_id, error=error)
    return JSONResponse(status_code=status_code, content=body.model_dump(by_alias=True), headers=headers)


def _handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
    """도메인 예외 실패 형식 변환"""
    error = ErrorOut(code=exc.code, message=exc.message, details=exc.details)
    return _error_response(request, exc.status_code, error, exc.headers)


def _handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """요청 검증 실패 400 변환"""
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"][1:])
    error = ErrorOut(code="INVALID_REQUEST", message="요청 형식이 올바르지 않습니다.", details={"field": field})
    return _error_response(request, status.HTTP_400_BAD_REQUEST, error)


def _handle_http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """프레임워크 HTTP 예외 실패 형식 변환"""
    code, message = _DEFAULT_ERRORS.get(exc.status_code, _FALLBACK_ERROR)
    return _error_response(request, exc.status_code, ErrorOut(code=code, message=message))


def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """예상 못 한 예외 500 변환"""
    _logger.exception("unexpected error", exc_info=exc)
    code, message = _FALLBACK_ERROR
    return _error_response(request, status.HTTP_500_INTERNAL_SERVER_ERROR, ErrorOut(code=code, message=message))
