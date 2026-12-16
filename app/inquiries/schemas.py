from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

from app.core.schemas import CamelModel
from app.inquiries.enums import InquiryType


class InquiryRequest(CamelModel):
    """문의 종류와 제목, 내용"""

    type: InquiryType
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class InquiryCreatedOut(CamelModel):
    """접수된 문의의 id와 시각"""

    inquiry_id: UUID
    created_at: datetime
