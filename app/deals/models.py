from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core import ids
from app.core.orm import Base, enum_type
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.signals.enums import LoweredReason, Tier


class Deal(Base):
    """기사 하나에 담당자 하나인 영업 건"""

    __tablename__ = "deals"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), unique=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    stage: Mapped[DealStage] = mapped_column(enum_type(DealStage, "deal_stage"), default=DealStage.ASSIGNED, index=True)
    stage_changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    target_product: Mapped[str | None] = mapped_column(String(100))
    meeting_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    contact_name: Mapped[str | None] = mapped_column(String(50))
    contact_email: Mapped[str | None] = mapped_column(String(255))
    contact_phone: Mapped[str | None] = mapped_column(String(30))
    claimed_tier: Mapped[Tier | None] = mapped_column(enum_type(Tier, "tier"))
    claimed_lowered_reason: Mapped[LoweredReason | None] = mapped_column(enum_type(LoweredReason, "lowered_reason"))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")

    owner: Mapped[User] = relationship(lazy="raise")
    result: Mapped["DealResult | None"] = relationship(lazy="raise")


class DealStageHistory(Base):
    """영업 건이 단계에 들어간 기록"""

    __tablename__ = "deal_stage_histories"
    __table_args__ = (Index("ix_deal_stage_histories_deal_id_entered_at", "deal_id", "entered_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"))
    stage: Mapped[DealStage] = mapped_column(enum_type(DealStage, "deal_stage"))
    entered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    changed_by_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))


class DealResult(Base):
    """영업 건의 종결 결과"""

    __tablename__ = "deal_results"

    deal_id: Mapped[UUID] = mapped_column(ForeignKey("deals.id"), primary_key=True)
    inbody_won: Mapped[bool]
    org_purchased: Mapped[OrgPurchased] = mapped_column(enum_type(OrgPurchased, "org_purchased"))
    purchase_route: Mapped[PurchaseRoute] = mapped_column(enum_type(PurchaseRoute, "purchase_route"))
    bid_notice_no: Mapped[str | None] = mapped_column(String(40))
    contract_amount_krw: Mapped[int | None] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(String(1000))
