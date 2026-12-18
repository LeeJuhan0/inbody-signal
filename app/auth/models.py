from datetime import datetime
from uuid import UUID

from sqlalchemy import CHAR, DateTime, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.auth.enums import IdentityProvider, UserRole
from app.core import ids
from app.core.orm import Base, enum_type


class User(Base):
    """내부 사용자 권한 사번 부서"""

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    name: Mapped[str] = mapped_column(String(50))
    role: Mapped[UserRole] = mapped_column(enum_type(UserRole, "user_role"), default=UserRole.MEMBER)
    employee_no: Mapped[str | None] = mapped_column(String(30), unique=True)
    department: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(default=True)


class UserIdentity(Base):
    """사용자에 연결된 로그인 수단"""

    __tablename__ = "user_identities"
    __table_args__ = (UniqueConstraint("provider", "subject"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[IdentityProvider] = mapped_column(enum_type(IdentityProvider, "identity_provider"))
    subject: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    email: Mapped[str | None] = mapped_column(String(255))

    def change_password_hash(self, password_hash: str) -> None:
        """비밀번호 해시 교체"""
        self.password_hash = password_hash


class RefreshToken(Base):
    """Refresh 토큰 해시 만료 폐기 교체"""

    __tablename__ = "refresh_tokens"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaced_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("refresh_tokens.id"))

    def revoke(self, revoked_at: datetime, replaced_by_id: UUID) -> None:
        """폐기 시각과 교체한 토큰 기록"""
        self.revoked_at = revoked_at
        self.replaced_by_id = replaced_by_id

