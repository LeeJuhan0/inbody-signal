import re
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, Request, Response
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import HTMLResponse

from app.admin import router as admin_router
from app.auth import router as auth_router
from app.bids import router as bids_router
from app.cases import router as cases_router
from app.comments import router as comments_router
from app.core import handlers, ids
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.core.schemas import CamelModel
from app.deals import router as deals_router
from app.inquiries import router as inquiries_router
from app.organizations import router as organizations_router
from app.feed import router as feed_router

_TRACE_HEADER = "X-Trace-Id"
_TRACE_ID_PATTERN = re.compile(r"[A-Za-z0-9-]{1,64}")


class HealthOut(CamelModel):
    """헬스체크 응답 프로세스 생존"""

    status: str


def _trace_id_of(request: Request) -> str:
    """요청 헤더 traceId 검증 없으면 생성"""
    received = request.headers.get(_TRACE_HEADER, "")

    if _TRACE_ID_PATTERN.fullmatch(received):
        return received

    return ids.new_id().hex


def create_app() -> FastAPI:
    """앱 조립 미들웨어 예외 핸들러"""
    app = FastAPI(title="InBody Signal", docs_url=None, redoc_url=None, openapi_url=None)
    handlers.register(app)
    app.include_router(auth_router.router)
    app.include_router(feed_router.router)
    app.include_router(feed_router.internal_router)
    app.include_router(comments_router.router)
    app.include_router(cases_router.router)
    app.include_router(bids_router.router)
    app.include_router(organizations_router.router)
    app.include_router(deals_router.router)
    app.include_router(inquiries_router.router)
    app.include_router(admin_router.router)

    @app.middleware("http")
    async def _attach_trace_id(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """traceId 요청 상태 저장 응답 헤더"""
        request.state.trace_id = _trace_id_of(request)
        response = await call_next(request)
        response.headers[_TRACE_HEADER] = request.state.trace_id
        return response

    @app.get("/health", response_model=HealthOut)
    def _health() -> HealthOut:
        """프로세스 생존 확인 저장소 미포함"""
        return HealthOut(status="ok")

    @app.get("/openapi.json", include_in_schema=False)
    def _openapi() -> dict[str, Any]:
        """설정으로 켠 곳에서만 여는 API 명세"""
        if not get_settings().docs_enabled:
            raise NotFoundError()

        return app.openapi()

    @app.get("/docs", include_in_schema=False)
    def _docs() -> HTMLResponse:
        """설정으로 켠 곳에서만 여는 스웨거 화면"""
        if not get_settings().docs_enabled:
            raise NotFoundError()

        return get_swagger_ui_html(openapi_url="/openapi.json", title="InBody Signal")

    return app


app = create_app()
