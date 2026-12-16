from datetime import datetime

from sqlalchemy import DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core import clock


class Base(DeclarativeBase):
    """엔티티 선언 베이스 생성 수정 시각"""

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=clock.now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=clock.now_utc, onupdate=clock.now_utc
    )
