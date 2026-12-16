from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core import clock


class Base(DeclarativeBase):
    """엔티티 선언 베이스 생성 수정 시각"""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=clock.now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=clock.now_utc, onupdate=clock.now_utc
    )


def enum_type(enum_class: type[StrEnum], name: str) -> Enum:
    """StrEnum 값으로 저장하는 DB enum 타입"""
    return Enum(enum_class, name=name, values_callable=lambda members: [member.value for member in members])
