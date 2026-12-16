import secrets
from datetime import datetime
from functools import lru_cache
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth import repository, utils
from app.auth.enums import UserRole
from app.auth.exceptions import (
    AccountInputError,
    AccountNotAllowedError,
    InvalidCredentialsError,
    LoginIdNotFoundError,
    LoginIdTakenError,
    RefreshTokenInvalidError,
)
from app.auth.models import RefreshToken
from app.auth.schemas import IdentityOut, LoginRequest, MeOut, TokenOut
from app.clients import postgres
from app.core import clock, ids
from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError


@lru_cache
def _dummy_password_hash() -> str:
    """없는 아이디의 응답 시간을 맞출 해시"""
    return utils.hash_password(secrets.token_urlsafe(16))


def login(request: LoginRequest) -> tuple[TokenOut, str]:
    """아이디 비밀번호 검증 토큰 발급"""
    with postgres.transaction() as session:
        identity = repository.find_password_identity(session, request.login_id)
        password_hash = identity.password_hash if identity and identity.password_hash else _dummy_password_hash()
        if not utils.verify_password(password_hash, request.password) or identity is None:
            raise InvalidCredentialsError()

        user = repository.get_user(session, identity.user_id)
        if not utils.is_access_allowed(user.is_active):
            raise AccountNotAllowedError()

        token, refresh_token, _ = _issue_tokens(session, user.id, clock.now_utc())
        return token, refresh_token


def refresh(refresh_token: str | None) -> tuple[TokenOut, str]:
    """Refresh 토큰 교체와 Access 재발급"""
    if refresh_token is None:
        raise RefreshTokenInvalidError()

    now = clock.now_utc()
    with postgres.transaction() as session:
        saved = repository.find_refresh_token_for_update(session, utils.hash_refresh_token(refresh_token))
        if saved is None or saved.expires_at <= now:
            raise RefreshTokenInvalidError()

        user = repository.get_user(session, saved.user_id)
        is_reused = saved.replaced_by_id is not None
        is_allowed = utils.is_access_allowed(user.is_active)
        is_usable = saved.revoked_at is None and is_allowed
        if is_reused or not is_allowed:
            repository.revoke_refresh_tokens(session, user.id, now)
        if is_usable:
            token, new_refresh_token, new_saved = _issue_tokens(session, user.id, now)
            repository.replace_refresh_token(session, saved, new_saved.id, now)
            return token, new_refresh_token

    if not is_allowed and not is_reused:
        raise AccountNotAllowedError()
    raise RefreshTokenInvalidError()


def logout(refresh_token: str | None) -> None:
    """Refresh 토큰 폐기, 없어도 성공"""
    if refresh_token is None:
        return None

    with postgres.transaction() as session:
        repository.revoke_refresh_token(session, utils.hash_refresh_token(refresh_token), clock.now_utc())
    return None


def get_me(user_id: UUID) -> MeOut:
    """로그인한 사용자 본인 정보 조회"""
    with postgres.transaction() as session:
        user = repository.find_user(session, user_id)
        if user is None:
            raise UnauthorizedError()

        identities = repository.list_identities(session, user.id)
        return MeOut(
            user_id=user.id,
            name=user.name,
            email=utils.first_email([identity.email for identity in identities]),
            role=user.role,
            employee_no=user.employee_no,
            department=user.department,
            identities=[IdentityOut(provider=identity.provider) for identity in identities],
        )


def reset_password(login_id: str, password: str) -> None:
    """운영자의 비밀번호 교체와 Refresh 전체 폐기"""
    invalid_field = utils.invalid_account_field(login_id, login_id, password)
    if invalid_field is not None:
        raise AccountInputError(invalid_field)

    password_hash = utils.hash_password(password)
    with postgres.transaction() as session:
        identity = repository.find_password_identity(session, login_id)
        if identity is None:
            raise LoginIdNotFoundError()

        repository.change_password_hash(session, identity, password_hash)
        repository.revoke_refresh_tokens(session, identity.user_id, clock.now_utc())
    return None


def _issue_tokens(session: Session, user_id: UUID, now: datetime) -> tuple[TokenOut, str, RefreshToken]:
    """Access 발급과 새 Refresh 저장"""
    settings = get_settings()
    refresh_token = secrets.token_urlsafe(48)
    saved = repository.save_refresh_token(
        session, user_id, utils.hash_refresh_token(refresh_token), now + utils.REFRESH_TOKEN_TTL
    )
    access_token = utils.issue_access_token(user_id, ids.new_id(), now, settings.jwt_private_key, settings.jwt_key_id)
    expires_in = int(utils.ACCESS_TOKEN_TTL.total_seconds())
    return TokenOut(access_token=access_token, expires_in=expires_in), refresh_token, saved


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
