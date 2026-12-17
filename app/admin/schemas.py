from datetime import date, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.core.schemas import CamelModel, UserRefOut
from app.inquiries.enums import InquiryStatus, InquiryType


class InquiryListItemOut(CamelModel):
    """문의함 목록의 한 줄, 내용 제외"""

    inquiry_id: UUID
    type: InquiryType
    title: str
    author_name: str
    created_at: datetime
    status: InquiryStatus


class InquiryDetailOut(CamelModel):
    """문의 한 건의 내용과 처리 기록"""

    inquiry_id: UUID
    type: InquiryType
    title: str
    content: str
    author: UserRefOut
    created_at: datetime
    status: InquiryStatus
    admin_note: str | None
    answered_at: datetime | None
    answered_by: UserRefOut | None


class InquiryUpdateRequest(CamelModel):
    """문의 처리 상태와 내부 메모 수정 요청"""

    status: InquiryStatus | None = None
    admin_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @model_validator(mode="after")
    def _check_any_key(self) -> Self:
        """바꿀 키가 하나는 있는지 확인"""
        if self.status is None and "admin_note" not in self.model_fields_set:
            raise ValueError("바꿀 값이 없습니다")
        return self


class PeriodOut(CamelModel):
    """집계에 실제로 쓴 기간, 양 끝 포함"""

    from_: date = Field(serialization_alias="from")
    to: date


class OverviewTierCountsOut(CamelModel):
    """올라온 당시 판정으로 나눈 기사 수"""

    now: int
    watch: int
    lowered: int


class OverviewOut(CamelModel):
    """대시보드 맨 위의 숫자"""

    period: PeriodOut
    stats_updated_at: datetime | None
    collected_count: int
    tier_counts: OverviewTierCountsOut
    claimed_count: int
    closed_count: int
    open_inquiry_count: int
    won_count: int
    contract_amount_krw: int
