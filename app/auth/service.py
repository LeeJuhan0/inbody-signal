import secrets
from functools import lru_cache
from uuid import UUID

from app.auth import repository, utils
from app.auth.enums import UserRole
from app.auth.exceptions import (
    AccountInputError,
    AccountNotAllowedError,
    InvalidCredentialsError,
    LoginIdTakenError,
)
from app.auth.schemas import LoginRequest, TokenOut
from app.clients import postgres
from app.core import clock, ids
from app.core.config import get_settings


@lru_cache
def _dummy_password_hash() -> str:
    """없는 아이디의 응답 시간을 맞출 해시"""
    return utils.hash_password(secrets.token_urlsafe(16))


def login(request: LoginRequest) -> tuple[TokenOut, str]:
    """아이디 비밀번호 검증 토큰 발급"""
    settings = get_settings()
    with postgres.transaction() as session:
        identity = repository.find_password_identity(session, request.login_id)
        password_hash = identity.password_hash if identity and identity.password_hash else _dummy_password_hash()
        if not utils.verify_password(password_hash, request.password) or identity is None:
            raise InvalidCredentialsError()

        user = repository.get_user(session, identity.user_id)
        if not utils.is_access_allowed(user.is_active):
            raise AccountNotAllowedError()

        now = clock.now_utc()
        refresh_token = secrets.token_urlsafe(48)
        repository.save_refresh_token(
            session, user.id, utils.hash_refresh_token(refresh_token), now + utils.REFRESH_TOKEN_TTL
        )
        access_token = utils.issue_access_token(
            user.id, ids.new_id(), now, settings.jwt_private_key, settings.jwt_key_id
        )
        expires_in = int(utils.ACCESS_TOKEN_TTL.total_seconds())
        return TokenOut(access_token=access_token, expires_in=expires_in), refresh_token


def create_account(login_id: str, name: str, password: str, is_admin: bool) -> UUID:
    """운영자가 만드는 사용자와 비밀번호 로그인 수단"""
    invalid_field = utils.invalid_account_field(login_id, name, password)
    if invalid_field is not None:
        raise AccountInputError(invalid_field)

    password_hash = utils.hash_password(password)
    role = UserRole.ADMIN if is_admin else UserRole.MEMBER
    with postgres.transaction() as session:
        if repository.find_password_identity(session, login_id) is not None:
            raise LoginIdTakenError()

        user = repository.save_user(session, name, role)
        repository.save_password_identity(session, user.id, login_id, password_hash)
        return user.id
