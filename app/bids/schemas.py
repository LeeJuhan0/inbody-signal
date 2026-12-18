from datetime import date
from typing import Annotated
from uuid import UUID

from app.bids.enums import ProcurementStatus
from app.core.schemas import CamelModel, CamelValue


class ProcurementOut(CamelModel):
    """기사 한 건의 조달 대조 요약"""

    signal_id: UUID
    status: Annotated[ProcurementStatus, CamelValue]
    first_notice_date: date | None
    notice_title: str | None
    notice_url: str | None
    org_notice_count: int


class NoticeOut(CamelModel):
    """공고 한 건의 이름과 주소"""

    notice_no: str
    title: str
    notice_url: str | None
