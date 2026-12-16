from datetime import date
from uuid import UUID

from sqlalchemy import BigInteger, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.orm import Base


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
