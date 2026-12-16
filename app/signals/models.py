from datetime import date, datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.bids.enums import ProcurementStatus
from app.core import ids
from app.core.orm import Base, enum_type
from app.signals.enums import AnalysisStatus, EvalLabel, LoweredReason, NegReason, Tier, TopicType

EMBEDDING_DIMENSIONS = 1024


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


class SignalRestore(Base):
    """무관으로 내려간 기사를 되돌린 기록"""

    __tablename__ = "signal_restores"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    restored_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class SignalEval(Base):
    """결과가 확정된 평가 데이터 한 건"""

    __tablename__ = "signal_evals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID | None] = mapped_column(ForeignKey("signals.id"), unique=True)
    article_url: Mapped[str] = mapped_column(String(1000))
    article_title: Mapped[str] = mapped_column(String(300))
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


class SignalMark(Base):
    """사용자별 기사 관심과 저장 표시"""

    __tablename__ = "signal_marks"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    liked: Mapped[bool] = mapped_column(default=False)
    saved: Mapped[bool] = mapped_column(default=False)
