from dataclasses import dataclass
from datetime import date
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.admin.enums import RuleErrorType
from app.bids.enums import ProcurementStatus
from app.core.orm import Base
from app.signals.enums import EvalLabel, LoweredReason, NegReason, Tier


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


@dataclass(frozen=True)
class EvalFact:
    """평가 데이터 한 행에서 판정 품질에 쓰는 값"""

    case_id: UUID
    title: str
    published_at: date
    label: EvalLabel
    neg_reason: NegReason | None
    predicted_tier: Tier | None
    predicted_lowered_reason: LoweredReason | None
    procurement_status: ProcurementStatus | None

    @property
    def is_lowered(self) -> bool:
        """규칙이 내려 보낸 기사인지"""
        return self.predicted_tier == Tier.LOWERED

    @property
    def is_post_opening(self) -> bool:
        """음성이고 사유가 사후 기사인지"""
        return self.label == EvalLabel.NEGATIVE and self.neg_reason == NegReason.POST_OPENING

    @property
    def should_be_lowered(self) -> bool:
        """라벨대로라면 내려갔어야 하는 기사인지"""
        return self.label == EvalLabel.IRRELEVANT or self.is_post_opening


@dataclass(frozen=True)
class RuleError:
    """규칙이 틀린 기사 한 줄"""

    error_type: RuleErrorType
    fact: EvalFact
    expected: str
    actual: str
    reason: str
