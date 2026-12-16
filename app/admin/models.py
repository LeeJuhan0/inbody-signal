from datetime import date
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.core.orm import Base


class DailySignalStat(Base):
    """날짜별 기사 통계 하루 한 행"""

    __tablename__ = "daily_signal_stats"

    stat_date: Mapped[date] = mapped_column(primary_key=True)
    collected_count: Mapped[int] = mapped_column(default=0)
    now_count: Mapped[int] = mapped_column(default=0)
    watch_count: Mapped[int] = mapped_column(default=0)
    lowered_irrelevant_count: Mapped[int] = mapped_column(default=0)
    lowered_ordered_count: Mapped[int] = mapped_column(default=0)
    lowered_post_count: Mapped[int] = mapped_column(default=0)
    restored_count: Mapped[int] = mapped_column(default=0)
    inquiry_count: Mapped[int] = mapped_column(default=0)


class DailyUserStat(Base):
    """날짜와 담당자별 영업 통계"""

    __tablename__ = "daily_user_stats"

    stat_date: Mapped[date] = mapped_column(primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    claimed_count: Mapped[int] = mapped_column(default=0)
    stage_change_count: Mapped[int] = mapped_column(default=0)
    closed_count: Mapped[int] = mapped_column(default=0)
    won_count: Mapped[int] = mapped_column(default=0)
    contract_amount_krw: Mapped[int] = mapped_column(BigInteger, default=0)
