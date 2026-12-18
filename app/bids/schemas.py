from datetime import date
from typing import Annotated, Self
from uuid import UUID

from app.bids.enums import ProcurementStatus
from app.bids.models import BidNotice, SignalProcurement
from app.core.schemas import CamelModel, CamelValue


class ProcurementOut(CamelModel):
    """기사 한 건의 조달 대조 요약"""

    signal_id: UUID
    status: Annotated[ProcurementStatus, CamelValue]
    first_notice_date: date | None
    notice_title: str | None
    notice_url: str | None
    org_notice_count: int

    @classmethod
    def of(cls, procurement: SignalProcurement, notice: BidNotice | None) -> Self:
        """조달 대조 요약과 첫 공고로 조립"""
        return cls(
            signal_id=procurement.signal_id,
            status=procurement.status,
            first_notice_date=procurement.first_notice_date,
            notice_title=notice.title if notice else None,
            notice_url=notice.notice_url if notice else None,
            org_notice_count=procurement.org_notice_count,
        )


class NoticeOut(CamelModel):
    """공고 한 건의 이름과 주소"""

    notice_no: str
    title: str
    notice_url: str | None

    @classmethod
    def of(cls, notice: BidNotice) -> Self:
        """공고 한 건으로 조립"""
        return cls(notice_no=notice.bid_notice_no, title=notice.title, notice_url=notice.notice_url)
