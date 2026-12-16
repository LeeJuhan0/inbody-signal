from fastapi import APIRouter, Cookie, Depends, Response, status

from app import deps
from app.auth import service, utils
from app.auth.schemas import LoginRequest, TokenOut
from app.core.schemas import ApiResponse

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_refresh_cookie(response: Response, refresh_token: str) -> None:
    """Refresh 토큰을 스크립트가 못 읽는 쿠키로"""
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=int(utils.REFRESH_TOKEN_TTL.total_seconds()),
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="strict",
    )
    return None


@router.post("/login", response_model=ApiResponse[TokenOut])
def login(
    request_body: LoginRequest,
    response: Response,
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[TokenOut]:
    """로그인 Access 본문 Refresh 쿠키 응답"""
    token, refresh_token = service.login(request_body)
    _set_refresh_cookie(response, refresh_token)
    return ApiResponse(trace_id=trace_id, data=token)


@router.post("/token/refresh", response_model=ApiResponse[TokenOut], dependencies=[Depends(deps.verify_origin)])
def refresh(
    response: Response,
    refresh_token: str | None = Cookie(default=None),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[TokenOut]:
    """Refresh 쿠키로 Access 재발급 쿠키 교체"""
    token, new_refresh_token = service.refresh(refresh_token)
    _set_refresh_cookie(response, new_refresh_token)
    return ApiResponse(trace_id=trace_id, data=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(deps.verify_origin)])
def logout(response: Response, refresh_token: str | None = Cookie(default=None)) -> None:
    """Refresh 폐기와 쿠키 삭제"""
    service.logout(refresh_token)
    response.delete_cookie(REFRESH_COOKIE_NAME, path=REFRESH_COOKIE_PATH, httponly=True, secure=True, samesite="strict")
    return None
