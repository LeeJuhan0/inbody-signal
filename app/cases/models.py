from datetime import date, datetime
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, ForeignKey, Index, String, Text, Uuid
from sqlalchemy import ForeignKey, Index, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.bids.enums import ProcurementStatus
from app.core import ids
from app.core.orm import Base, enum_type
from app.deals.enums import PurchaseRoute
from app.signals.enums import LoweredReason, Tier, TopicType
from app.signals.enums import EvalLabel, LabelSource, LoweredReason, NegReason, Tier, TopicType

EMBEDDING_DIMENSIONS = 1024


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


class SignalSimilarCase(Base):
    """기사에 미리 구해 둔 참고 사례"""

    __tablename__ = "signal_similar_cases"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    rank: Mapped[int] = mapped_column(primary_key=True)
    signal_eval_id: Mapped[UUID] = mapped_column(ForeignKey("signal_evals.id"))
