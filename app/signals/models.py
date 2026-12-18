from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.bids.enums import ProcurementStatus
from app.bids.models import SignalProcurement
from app.core import ids
from app.core.orm import Base, enum_type
from app.deals.enums import PurchaseRoute
from app.deals.models import Deal
from app.signals import utils
from app.signals.enums import AnalysisStatus, ClusterAction, EvalLabel, LabelSource, LoweredReason, NegReason, Tier, TopicType

EMBEDDING_DIMENSIONS = 1024


@dataclass(frozen=True)
class TierJudgment:
    """단계 판정 결과와 사유 문구"""

    tier: Tier
    lowered_reason: LoweredReason | None
    reason: str


class Signal(Base):
    """기사 원문 제목 발행일 분석 상태"""

    __tablename__ = "signals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    article_url: Mapped[str] = mapped_column(String(1000), unique=True)
    title: Mapped[str] = mapped_column(String(300))
    publisher: Mapped[str | None] = mapped_column(String(100))
    published_at: Mapped[date] = mapped_column(index=True)
    body: Mapped[str | None] = mapped_column(Text)
    submitted_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    analysis_status: Mapped[AnalysisStatus] = mapped_column(
        enum_type(AnalysisStatus, "analysis_status"), default=AnalysisStatus.ANALYZING
    )
    cluster_id: Mapped[UUID] = mapped_column(Uuid, default=ids.new_id, index=True)

    analysis: Mapped["SignalAnalysis | None"] = relationship(lazy="raise")
    restore: Mapped["SignalRestore | None"] = relationship(lazy="raise")
    override: Mapped["SignalOverride | None"] = relationship(lazy="raise")
    procurement: Mapped[SignalProcurement | None] = relationship(lazy="raise")
    deal: Mapped[Deal | None] = relationship(lazy="raise")

    def judge_feed_tier(self, today: date, now_window_months: int) -> TierJudgment:
        """담당자가 정한 단계를 먼저 본 피드 판정"""
        if self.override is None:
            return self.judge_tier(today, now_window_months)

        if self.override.tier == Tier.LOWERED:
            return TierJudgment(Tier.LOWERED, LoweredReason.HELD, f"담당자 보류: {self.override.set_by.name}")

        return TierJudgment(self.override.tier, None, f"담당자가 올림: {self.override.set_by.name}")

    def judge_tier(self, today: date, now_window_months: int) -> TierJudgment:
        """오늘 기준 단계와 사유 문구 판정"""
        topic_type = self.analysis.topic_type if self.analysis else None
        open_date = self.analysis.expected_open_date if self.analysis else None

        if topic_type == TopicType.OTHER and self.restore is None:
            return TierJudgment(Tier.LOWERED, LoweredReason.IRRELEVANT, "무관: 주제 유형이 기타")

        if self.procurement is not None and self.procurement.status == ProcurementStatus.ALREADY_ORDERED:
            notice_date = self.procurement.first_notice_date
            reason = f"이미 발주됨: 공고 {notice_date}" if notice_date else "이미 발주됨"
            return TierJudgment(Tier.LOWERED, LoweredReason.ALREADY_ORDERED, reason)

        if topic_type == TopicType.OPERATING:
            return TierJudgment(Tier.LOWERED, LoweredReason.POST_OPENING, "사후 기사: 운영/이용")

        if self.deal is not None:
            return TierJudgment(Tier.WATCH, None, f"담당자 지정됨: {self.deal.owner.name}")

        if topic_type == TopicType.OPENING:
            return TierJudgment(Tier.WATCH, None, "개소 직후: 개소 알림 기사")

        if open_date is None:
            return TierJudgment(Tier.WATCH, None, "기사에 시기 없음")

        if open_date < today:
            return TierJudgment(Tier.WATCH, None, f"개소일 지남: 예상 개소일 {open_date}")

        if open_date <= utils.add_months(today, now_window_months):
            days_left = (open_date - today).days
            return TierJudgment(Tier.NOW, None, f"개소 예정 {open_date}({days_left}일 남음), 담당자 없음")

        return TierJudgment(Tier.WATCH, None, f"개소 예정까지 {now_window_months}개월 넘게 남음")

    def attach_deal(self, deal: Deal) -> None:
        """담당한 영업 건 연결"""
        self.deal = deal

    def resubmit(self, values: dict[str, Any], now: datetime) -> None:
        """다시 받은 원문 값으로 덮고 분석 중으로"""
        for name, value in values.items():
            setattr(self, name, value)
        self.analysis_status = AnalysisStatus.ANALYZING
        self.updated_at = now

    def correct_published_at(self, published_at: date | None, today: date) -> None:
        """모델이 읽은 게재일이 미래가 아니면 반영"""
        if published_at is not None and published_at <= today:
            self.published_at = published_at

    def finish_analysis(self) -> None:
        """분석 완료로 기록"""
        self.analysis_status = AnalysisStatus.DONE

    def fail_analysis(self) -> None:
        """분석 실패로 기록"""
        self.analysis_status = AnalysisStatus.FAILED

    def join_cluster(self, cluster_id: UUID) -> None:
        """같은 사건의 묶음에 들어감"""
        self.cluster_id = cluster_id

    def set_restore(self, restore: SignalRestore) -> None:
        """무관 되돌리기 기록 연결"""
        self.restore = restore

    def set_override(self, override: SignalOverride | None) -> None:
        """담당자가 정한 단계를 연결하거나 지움"""
        self.override = override


class SignalAnalysis(Base):
    """모델이 기사 원문에서 읽은 값"""

    __tablename__ = "signal_analyses"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    org_name: Mapped[str | None] = mapped_column(String(100))
    organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    facility_type: Mapped[str | None] = mapped_column(String(30))
    topic_type: Mapped[TopicType | None] = mapped_column(enum_type(TopicType, "topic_type"))
    evidence_sentence: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list[str] | None] = mapped_column(JSONB)
    expected_open_text: Mapped[str | None] = mapped_column(String(100))
    expected_open_date: Mapped[date | None] = mapped_column(index=True)
    budget_stage: Mapped[int | None]
    budget_amount_krw: Mapped[int | None] = mapped_column(BigInteger)
    dept_name: Mapped[str | None] = mapped_column(String(100))
    dept_evidence: Mapped[str | None] = mapped_column(Text)


class SignalAnalysisHistory(Base):
    """분석할 때마다 한 행씩 쌓는 값 이력"""

    __tablename__ = "signal_analysis_histories"
    __table_args__ = (Index("ix_signal_analysis_histories_signal_id_created_at", "signal_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"))
    org_name: Mapped[str | None] = mapped_column(String(100))
    organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"))
    facility_type: Mapped[str | None] = mapped_column(String(30))
    topic_type: Mapped[TopicType | None] = mapped_column(enum_type(TopicType, "topic_type"))
    evidence_sentence: Mapped[str | None] = mapped_column(Text)
    keywords: Mapped[list[str] | None] = mapped_column(JSONB)
    expected_open_text: Mapped[str | None] = mapped_column(String(100))
    expected_open_date: Mapped[date | None]
    budget_stage: Mapped[int | None]
    budget_amount_krw: Mapped[int | None] = mapped_column(BigInteger)
    dept_name: Mapped[str | None] = mapped_column(String(100))
    dept_evidence: Mapped[str | None] = mapped_column(Text)


class SignalRestore(Base):
    """무관으로 내려간 기사를 되돌린 기록"""

    __tablename__ = "signal_restores"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    restored_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class SignalOverride(Base):
    """담당자가 규칙 대신 직접 정한 기사 단계"""

    __tablename__ = "signal_overrides"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    set_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    tier: Mapped[Tier] = mapped_column(enum_type(Tier, "tier"))

    set_by: Mapped[User] = relationship(lazy="raise")


class SignalClusterEdit(Base):
    """기사가 묶이거나 빠진 기록 한 건"""

    __tablename__ = "signal_cluster_edits"
    __table_args__ = (Index("ix_signal_cluster_edits_created_at", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[ClusterAction] = mapped_column(enum_type(ClusterAction, "cluster_action"))


class SignalEval(Base):
    """결과가 확정된 평가 데이터 한 건"""

    __tablename__ = "signal_evals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID | None] = mapped_column(ForeignKey("signals.id"), unique=True)
    article_url: Mapped[str] = mapped_column(String(1000))
    article_title: Mapped[str] = mapped_column(String(300))
    publisher: Mapped[str | None] = mapped_column(String(100))
    body: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[date]
    org_name: Mapped[str] = mapped_column(String(100))
    facility_type: Mapped[str | None] = mapped_column(String(30))
    topic_type: Mapped[TopicType | None] = mapped_column(enum_type(TopicType, "topic_type"))
    label: Mapped[EvalLabel] = mapped_column(enum_type(EvalLabel, "eval_label"), index=True)
    neg_reason: Mapped[NegReason | None] = mapped_column(enum_type(NegReason, "neg_reason"))
    bid_notice_no: Mapped[str | None] = mapped_column(String(40))
    notice_date: Mapped[date | None]
    win_result: Mapped[str | None] = mapped_column(String(30))
    predicted_tier: Mapped[Tier | None] = mapped_column(enum_type(Tier, "tier"))
    predicted_lowered_reason: Mapped[LoweredReason | None] = mapped_column(enum_type(LoweredReason, "lowered_reason"))
    procurement_status: Mapped[ProcurementStatus | None] = mapped_column(
        enum_type(ProcurementStatus, "procurement_status")
    )
    confirmed_at: Mapped[date] = mapped_column(index=True)
    purchase_route: Mapped[PurchaseRoute] = mapped_column(
        enum_type(PurchaseRoute, "purchase_route"), default=PurchaseRoute.BID, server_default=PurchaseRoute.BID
    )
    label_source: Mapped[LabelSource] = mapped_column(
        enum_type(LabelSource, "label_source"), default=LabelSource.G2B_VERIFIED, server_default=LabelSource.G2B_VERIFIED
    )

    def update_purchase(self, purchase_route: PurchaseRoute | None, bid_notice_no: str | None) -> None:
        """영업 결과의 구매 경로와 공고 번호 반영"""
        self.purchase_route = purchase_route
        self.bid_notice_no = bid_notice_no


class SignalSimilarCase(Base):
    """기사에 미리 구해 둔 참고 사례"""

    __tablename__ = "signal_similar_cases"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    rank: Mapped[int] = mapped_column(primary_key=True)
    signal_eval_id: Mapped[UUID] = mapped_column(ForeignKey("signal_evals.id"))


class SignalChunk(Base):
    """기사나 평가 데이터의 청크와 임베딩"""

    __tablename__ = "signal_chunks"
    __table_args__ = (
        Index("ix_signal_chunks_signal_id_slot", "signal_id", "slot"),
        Index("ix_signal_chunks_signal_eval_id_slot", "signal_eval_id", "slot"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID | None] = mapped_column(ForeignKey("signals.id"))
    signal_eval_id: Mapped[UUID | None] = mapped_column(ForeignKey("signal_evals.id"))
    slot: Mapped[str] = mapped_column(String(20))
    text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSIONS))


class SimEval(Base):
    """참고 사례 검색 품질 평가 실행 한 번"""

    __tablename__ = "sim_evals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    embedding_model: Mapped[str] = mapped_column(String(100))
    n_train: Mapped[int]
    n_test: Mapped[int]
    accuracy: Mapped[float | None]
    positive_precision: Mapped[float | None]
    positive_recall: Mapped[float | None]
    irrelevant_recall: Mapped[float | None]


class Comment(Base):
    """기사에 달린 댓글"""

    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_signal_id_created_at", "signal_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(String(1000))

    author: Mapped[User] = relationship(lazy="raise")


class SignalMark(Base):
    """사용자별 기사 관심과 저장 표시"""

    __tablename__ = "signal_marks"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    liked: Mapped[bool] = mapped_column(default=False)
    saved: Mapped[bool] = mapped_column(default=False)
