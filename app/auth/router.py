from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, Response, status

from app import deps
from app.auth import service, utils
from app.auth.schemas import LoginRequest, MeOut, SignupOut, SignupRequest, TokenOut
from app.core.schemas import ApiResponse

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"

router = APIRouter(prefix="/api", tags=["auth"])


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


@router.post("/auth/login", response_model=ApiResponse[TokenOut])
async def login(
    request_body: LoginRequest,
    response: Response,
    session: deps.DbSession,
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[TokenOut]:
    """로그인 Access 본문 Refresh 쿠키 응답"""
    token, refresh_token = await service.login(session, request_body)
    _set_refresh_cookie(response, refresh_token)
    return ApiResponse(trace_id=trace_id, data=token)


@router.post("/auth/signup", response_model=ApiResponse[SignupOut], status_code=status.HTTP_201_CREATED)
async def signup(
    request_body: SignupRequest, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[SignupOut]:
    """일반 계정 회원가입"""
    return ApiResponse(trace_id=trace_id, data=await service.signup(session, request_body))


@router.post("/auth/token/refresh", response_model=ApiResponse[TokenOut], dependencies=[Depends(deps.verify_origin)])
async def refresh(
    response: Response,
    session: deps.DbSession,
    refresh_token: str | None = Cookie(default=None),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[TokenOut]:
    """Refresh 쿠키로 Access 재발급 쿠키 교체"""
    token, new_refresh_token = await service.refresh(session, refresh_token)
    _set_refresh_cookie(response, new_refresh_token)
    return ApiResponse(trace_id=trace_id, data=token)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(deps.verify_origin)])
async def logout(response: Response, session: deps.DbSession, refresh_token: str | None = Cookie(default=None)) -> None:
    """Refresh 폐기와 쿠키 삭제"""
    await service.logout(session, refresh_token)
    response.delete_cookie(REFRESH_COOKIE_NAME, path=REFRESH_COOKIE_PATH, httponly=True, secure=True, samesite="strict")
    return None


@router.get("/me", response_model=ApiResponse[MeOut])
async def get_me(
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[MeOut]:
    """로그인한 사용자 본인 정보"""
    return ApiResponse(trace_id=trace_id, data=await service.get_me(session, user_id))
