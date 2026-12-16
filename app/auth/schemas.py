from pydantic import Field

from app.auth import utils
from app.core.schemas import CamelModel


class LoginRequest(CamelModel):
    """아이디 비밀번호 로그인 요청"""

    login_id: str = Field(min_length=1, max_length=utils.LOGIN_ID_MAX_LENGTH)
    password: str = Field(min_length=utils.PASSWORD_MIN_LENGTH, max_length=utils.PASSWORD_MAX_LENGTH)


class TokenOut(CamelModel):
    """Access 토큰과 남은 수명"""

    access_token: str
    expires_in: int
