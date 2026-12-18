from datetime import datetime
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app.auth.models import User
from app.core import ids
from app.core.exceptions import ForbiddenError, VersionConflictError
from app.core.orm import Base, enum_type
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.deals.exceptions import ClosedDealStageError, ContactRequiresMeetingError
from app.signals.enums import LoweredReason, Tier
from app.signals.models import Signal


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

    owner: Mapped[User] = relationship(lazy="joined", innerjoin=True)
    signal: Mapped[Signal] = relationship(lazy="raise", backref=backref("deal", uselist=False, lazy="raise"))
    result: Mapped["DealResult | None"] = relationship(lazy="raise")

    def start_edit(self, user_id: UUID, version: int) -> None:
        """담당자 본인과 버전을 확인하고 버전 올림"""
        if self.owner_id != user_id:
            raise ForbiddenError()

        if version != self.version:
            raise VersionConflictError(self.version)

        self.version += 1

    def change_stage(self, stage: DealStage, now: datetime) -> bool:
        """단계를 바꾸고 바뀌었는지 반환, 종결 건은 거부"""
        if stage == self.stage:
            return False

        if self.stage == DealStage.CLOSED:
            raise ClosedDealStageError()

        self.stage = stage
        self.stage_changed_at = now
        return True

    def set_target_product(self, target_product: str | None) -> None:
        """목표 제품 기록"""
        self.target_product = target_product or None

    def set_meeting(self, meeting_at: datetime | None, is_scheduled: bool) -> None:
        """미팅 일시 기록, 미팅이 없어지면 연락처도 지움"""
        self.meeting_at = meeting_at

        if not is_scheduled:
            self.clear_contact()

    def set_contact(self, name: str | None, email: str | None, phone: str | None) -> None:
        """미팅이 잡힌 건에만 연락처 세 칸 기록"""
        if self.meeting_at is None:
            raise ContactRequiresMeetingError()

        self.contact_name = name or None
        self.contact_email = email
        self.contact_phone = phone

    def clear_contact(self) -> None:
        """연락처 세 칸 지움"""
        self.contact_name = None
        self.contact_email = None
        self.contact_phone = None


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

    def record(
        self,
        inbody_won: bool,
        org_purchased: OrgPurchased,
        purchase_route: PurchaseRoute,
        bid_notice_no: str | None,
        contract_amount_krw: int | None,
        note: str | None,
        recorded_at: datetime,
    ) -> None:
        """결과 값을 새로 쓰거나 덮어씀"""
        self.inbody_won = inbody_won
        self.org_purchased = org_purchased
        self.purchase_route = purchase_route
        self.bid_notice_no = bid_notice_no
        self.contract_amount_krw = contract_amount_krw
        self.note = note
        self.updated_at = recorded_at

