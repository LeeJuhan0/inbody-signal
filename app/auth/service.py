import asyncio
import secrets
from datetime import datetime
from functools import lru_cache
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository, utils
from app.auth.enums import UserRole
from app.auth.exceptions import (
    AdminOnlyError,
    AccountInputError,
    AccountNotAllowedError,
    InvalidCredentialsError,
    LoginIdNotFoundError,
    LoginIdTakenError,
    RefreshTokenInvalidError,
)
from app.auth.models import RefreshToken
from app.auth.schemas import IdentityOut, LoginRequest, MeOut, SignupOut, SignupRequest, TokenOut
from app.core import clock, ids
from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError


@lru_cache
def _dummy_password_hash() -> str:
    """없는 아이디의 응답 시간을 맞출 해시"""
    return utils.hash_password(secrets.token_urlsafe(16))


async def login(session: AsyncSession, request: LoginRequest) -> tuple[TokenOut, str]:
    """아이디 비밀번호 검증 토큰 발급"""
    identity = await repository.find_password_identity(session, request.login_id)
    password_hash = identity.password_hash if identity and identity.password_hash else await asyncio.to_thread(_dummy_password_hash)

    if not await asyncio.to_thread(utils.verify_password, password_hash, request.password) or identity is None:
        raise InvalidCredentialsError()

    user = await repository.get_user(session, identity.user_id)

    if not utils.is_access_allowed(user.is_active):
        raise AccountNotAllowedError()

    token, refresh_token, _ = await _issue_tokens(session, user.id, clock.now_utc())
    return token, refresh_token


async def refresh(session: AsyncSession, refresh_token: str | None) -> tuple[TokenOut, str]:
    """Refresh 토큰 교체와 Access 재발급"""
    if refresh_token is None:
        raise RefreshTokenInvalidError()

    now = clock.now_utc()
    saved = await repository.find_refresh_token_for_update(session, utils.hash_refresh_token(refresh_token))

    if saved is None or saved.expires_at <= now:
        raise RefreshTokenInvalidError()

    user = await repository.get_user(session, saved.user_id)

    if saved.replaced_by_id is not None:
        await repository.revoke_refresh_tokens(session, user.id, now)
        raise RefreshTokenInvalidError()

    if not utils.is_access_allowed(user.is_active):
        await repository.revoke_refresh_tokens(session, user.id, now)
        raise AccountNotAllowedError()

    if saved.revoked_at is not None:
        raise RefreshTokenInvalidError()

    token, new_refresh_token, new_saved = await _issue_tokens(session, user.id, now)
    await repository.replace_refresh_token(session, saved, new_saved.id, now)
    return token, new_refresh_token


async def logout(session: AsyncSession, refresh_token: str | None) -> None:
    """Refresh 토큰 폐기, 없어도 성공"""
    if refresh_token is None:
        return None

    await repository.revoke_refresh_token(session, utils.hash_refresh_token(refresh_token), clock.now_utc())
    return None


async def get_me(session: AsyncSession, user_id: UUID) -> MeOut:
    """로그인한 사용자 본인 정보 조회"""
    user = await repository.find_user(session, user_id)

    if user is None:
        raise UnauthorizedError()

    identities = await repository.list_identities(session, user.id)
    return MeOut(
        user_id=user.id,
        name=user.name,
        email=utils.first_email([identity.email for identity in identities]),
        role=user.role,
        employee_no=user.employee_no,
        department=user.department,
        identities=[IdentityOut(provider=identity.provider) for identity in identities],
    )


async def reset_password(session: AsyncSession, login_id: str, password: str) -> None:
    """운영자의 비밀번호 교체와 Refresh 전체 폐기"""
    invalid_field = utils.invalid_account_field(login_id, login_id, password)

    if invalid_field is not None:
        raise AccountInputError(invalid_field)

    password_hash = await asyncio.to_thread(utils.hash_password, password)
    identity = await repository.find_password_identity(session, login_id)

    if identity is None:
        raise LoginIdNotFoundError()

    await repository.change_password_hash(session, identity, password_hash)
    await repository.revoke_refresh_tokens(session, identity.user_id, clock.now_utc())
    return None


async def _issue_tokens(session: AsyncSession, user_id: UUID, now: datetime) -> tuple[TokenOut, str, RefreshToken]:
    """Access 발급과 새 Refresh 저장"""
    settings = get_settings()
    refresh_token = secrets.token_urlsafe(48)
    saved = await repository.save_refresh_token(
        session, user_id, utils.hash_refresh_token(refresh_token), now + utils.REFRESH_TOKEN_TTL
    )
    access_token = utils.issue_access_token(user_id, ids.new_id(), now, settings.jwt_private_key, settings.jwt_key_id)
    expires_in = int(utils.ACCESS_TOKEN_TTL.total_seconds())
    return TokenOut(access_token=access_token, expires_in=expires_in), refresh_token, saved


async def create_account(session: AsyncSession, login_id: str, name: str, password: str, is_admin: bool) -> UUID:
    """운영자가 만드는 사용자와 비밀번호 로그인 수단"""
    invalid_field = utils.invalid_account_field(login_id, name, password)

    if invalid_field is not None:
        raise AccountInputError(invalid_field)

    password_hash = await asyncio.to_thread(utils.hash_password, password)
    role = UserRole.ADMIN if is_admin else UserRole.MEMBER

    if await repository.find_password_identity(session, login_id) is not None:
        raise LoginIdTakenError()

    user = await repository.save_user(session, name, role)
    repository.save_password_identity(session, user.id, login_id, password_hash)
    return user.id


async def signup(session: AsyncSession, request: SignupRequest) -> SignupOut:
    """화면에서 가입하는 일반 계정"""
    user_id = await create_account(session, request.login_id.strip(), request.name.strip(), request.password, False)
    return SignupOut(user_id=user_id)


async def ensure_admin(session: AsyncSession, user_id: UUID) -> UUID:
    """관리자인지 확인하고 사용자 id 돌려주기"""
    user = await repository.find_user(session, user_id)

    if user is None or not user.is_active:
        raise UnauthorizedError()

    if user.role != UserRole.ADMIN:
        raise AdminOnlyError()

    return user.id
