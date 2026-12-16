from fastapi import APIRouter, Depends, Response

from app import deps
from app.auth import service, utils
from app.auth.schemas import LoginRequest, TokenOut
from app.core.schemas import ApiResponse

REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/auth"

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=ApiResponse[TokenOut])
def login(
    request_body: LoginRequest,
    response: Response,
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[TokenOut]:
    """로그인 Access 본문 Refresh 쿠키 응답"""
    token, refresh_token = service.login(request_body)
    response.set_cookie(
        REFRESH_COOKIE_NAME,
        refresh_token,
        max_age=int(utils.REFRESH_TOKEN_TTL.total_seconds()),
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=True,
        samesite="strict",
    )
    return ApiResponse(trace_id=trace_id, data=token)
