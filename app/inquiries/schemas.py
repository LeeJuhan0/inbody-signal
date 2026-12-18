from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import StringConstraints

from app.core.schemas import CamelModel
from app.inquiries.enums import InquiryType
from app.inquiries.models import Inquiry


class InquiryRequest(CamelModel):
    """문의 종류와 제목, 내용"""

    type: InquiryType
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class InquiryCreatedOut(CamelModel):
    """접수된 문의의 id와 시각"""

    inquiry_id: UUID
    created_at: datetime

    @classmethod
    def of(cls, inquiry: Inquiry) -> Self:
        """저장된 문의로 조립"""
        return cls(inquiry_id=inquiry.id, created_at=inquiry.created_at)
