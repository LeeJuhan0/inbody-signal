from typing import Self
from uuid import UUID

from pydantic import Field, field_validator

from app.auth import utils
from app.auth.enums import IdentityProvider, UserRole
from app.auth.models import User, UserIdentity
from app.core.schemas import CamelModel


class LoginRequest(CamelModel):
    """아이디 비밀번호 로그인 요청"""

    login_id: str = Field(min_length=1, max_length=utils.LOGIN_ID_MAX_LENGTH)
    password: str = Field(min_length=utils.PASSWORD_MIN_LENGTH, max_length=utils.PASSWORD_MAX_LENGTH)


class SignupRequest(CamelModel):
    """회원가입 요청 아이디 이름 비밀번호"""

    login_id: str = Field(min_length=1, max_length=utils.LOGIN_ID_MAX_LENGTH)
    name: str = Field(min_length=1, max_length=utils.NAME_MAX_LENGTH)
    password: str = Field(min_length=utils.PASSWORD_MIN_LENGTH, max_length=utils.PASSWORD_MAX_LENGTH)

    @field_validator("login_id", "name")
    @classmethod
    def _strip(cls, value: str) -> str:
        """아이디와 이름의 앞뒤 공백 제거"""
        return value.strip()


class SignupOut(CamelModel):
    """가입한 사용자 id"""

    user_id: UUID

    @classmethod
    def of(cls, user_id: UUID) -> Self:
        """사용자 id로 조립"""
        return cls(user_id=user_id)


class TokenOut(CamelModel):
    """Access 토큰과 남은 수명"""

    access_token: str
    expires_in: int

    @classmethod
    def of(cls, access_token: str, expires_in: int) -> Self:
        """토큰과 남은 초로 조립"""
        return cls(access_token=access_token, expires_in=expires_in)


class IdentityOut(CamelModel):
    """사용자에 연결된 로그인 수단"""

    provider: IdentityProvider


class MeOut(CamelModel):
    """로그인한 사용자 본인 정보"""

    user_id: UUID
    name: str
    email: str | None
    role: UserRole
    employee_no: str | None
    department: str | None
    identities: list[IdentityOut]

    @classmethod
    def of(cls, user: User, identities: list[UserIdentity]) -> Self:
        """사용자와 로그인 수단으로 조립"""
        return cls(
            user_id=user.id,
            name=user.name,
            email=utils.first_email([identity.email for identity in identities]),
            role=user.role,
            employee_no=user.employee_no,
            department=user.department,
            identities=[IdentityOut(provider=identity.provider) for identity in identities],
        )
