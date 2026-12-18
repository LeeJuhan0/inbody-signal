from datetime import date
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.bids.enums import BidTiming, ProcurementStatus
from app.core.orm import Base, enum_type


class BidNotice(Base):
    """나라장터 입찰공고 원문 값"""

    __tablename__ = "bid_notices"

    bid_notice_no: Mapped[str] = mapped_column(String(40), primary_key=True)
    notice_date: Mapped[date] = mapped_column(index=True)
    title: Mapped[str] = mapped_column(String(300))
    notice_org: Mapped[str | None] = mapped_column(String(100))
    demand_org: Mapped[str | None] = mapped_column(String(100))
    demand_organization_id: Mapped[UUID | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    product_name: Mapped[str | None] = mapped_column(String(100))
    budget_krw: Mapped[int | None] = mapped_column(BigInteger)
    kind: Mapped[str | None] = mapped_column(String(30))
    official_name: Mapped[str | None] = mapped_column(String(50))
    official_phone: Mapped[str | None] = mapped_column(String(30))
    notice_url: Mapped[str | None] = mapped_column(String(500))


class BidMatch(Base):
    """기사와 공고를 짝지은 대조 원장"""

    __tablename__ = "bid_matches"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    bid_notice_no: Mapped[str] = mapped_column(ForeignKey("bid_notices.bid_notice_no"), primary_key=True)
    timing: Mapped[BidTiming] = mapped_column(enum_type(BidTiming, "bid_timing"))
    same_facility: Mapped[bool]
    matched_on: Mapped[str] = mapped_column(String(100))


class SignalProcurement(Base):
    """기사별 조달 대조 요약"""

    __tablename__ = "signal_procurements"

    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"), primary_key=True)
    status: Mapped[ProcurementStatus] = mapped_column(
        enum_type(ProcurementStatus, "procurement_status"), default=ProcurementStatus.NOT_FOUND
    )
    first_notice_date: Mapped[date | None]
    first_bid_notice_no: Mapped[str | None] = mapped_column(ForeignKey("bid_notices.bid_notice_no"))
    org_notice_count: Mapped[int] = mapped_column(default=0)
