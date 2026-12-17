from datetime import datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.enums import IdentityProvider, UserRole
from app.auth.exceptions import UserNotFoundError
from app.auth.models import RefreshToken, User, UserIdentity


def find_password_identity(session: Session, login_id: str) -> UserIdentity | None:
    """아이디로 비밀번호 로그인 수단 조회"""
    statement = select(UserIdentity).where(
        UserIdentity.provider == IdentityProvider.PASSWORD,
        UserIdentity.subject == login_id,
    )
    return session.scalars(statement).one_or_none()


def get_user(session: Session, user_id: UUID) -> User:
    """사용자 한 명, 없으면 예외"""
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFoundError()
    return user


def save_user(session: Session, name: str, role: UserRole) -> User:
    """사용자 저장 후 id 확정"""
    user = User(name=name, role=role)
    session.add(user)
    session.flush()
    return user


def save_password_identity(session: Session, user_id: UUID, login_id: str, password_hash: str) -> UserIdentity:
    """비밀번호 로그인 수단 저장"""
    identity = UserIdentity(
        user_id=user_id, provider=IdentityProvider.PASSWORD, subject=login_id, password_hash=password_hash
    )
    session.add(identity)
    return identity


def save_refresh_token(session: Session, user_id: UUID, token_hash: str, expires_at: datetime) -> RefreshToken:
    """Refresh 토큰 해시와 만료 시각 저장"""
    refresh_token = RefreshToken(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
    session.add(refresh_token)
    session.flush()
    return refresh_token


def find_refresh_token_for_update(session: Session, token_hash: str) -> RefreshToken | None:
    """해시로 Refresh 토큰 잠금 조회"""
    statement = select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
    return session.scalars(statement).one_or_none()


def replace_refresh_token(session: Session, old: RefreshToken, new_id: UUID, revoked_at: datetime) -> None:
    """쓴 Refresh 토큰 폐기와 교체 기록"""
    old.revoked_at = revoked_at
    old.replaced_by_id = new_id
    session.flush()
    return None


def revoke_refresh_tokens(session: Session, user_id: UUID, revoked_at: datetime) -> None:
    """사용자의 살아 있는 Refresh 토큰 모두 폐기"""
    statement = (
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )
    session.execute(statement)
    return None


def revoke_refresh_token(session: Session, token_hash: str, revoked_at: datetime) -> None:
    """해시가 같은 살아 있는 Refresh 토큰 폐기"""
    statement = (
        update(RefreshToken)
        .where(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=revoked_at)
    )
    session.execute(statement)
    return None


def find_user(session: Session, user_id: UUID) -> User | None:
    """id로 사용자 조회, 없으면 None"""
    return session.get(User, user_id)


def list_identities(session: Session, user_id: UUID) -> list[UserIdentity]:
    """사용자에 연결된 로그인 수단 목록"""
    statement = select(UserIdentity).where(UserIdentity.user_id == user_id).order_by(UserIdentity.id)
    return list(session.scalars(statement))


def change_password_hash(session: Session, identity: UserIdentity, password_hash: str) -> None:
    """로그인 수단의 비밀번호 해시 교체"""
    identity.password_hash = password_hash
    session.flush()
    return None
