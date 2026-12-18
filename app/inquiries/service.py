from datetime import timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core import clock
from app.core.exceptions import RateLimitedError
from app.inquiries import repository
from app.inquiries.schemas import InquiryCreatedOut, InquiryRequest

_INQUIRIES_PER_MINUTE = 3


async def create_inquiry(session: AsyncSession, user_id: UUID, request: InquiryRequest) -> InquiryCreatedOut:
    """로그인 사용자의 문의 저장"""
    a_minute_ago = clock.now_utc() - timedelta(minutes=1)

    if await repository.count_inquiries_since(session, user_id, a_minute_ago) >= _INQUIRIES_PER_MINUTE:
        raise RateLimitedError()

    inquiry = await repository.save_inquiry(session, user_id, request.type, request.title, request.content)
    return InquiryCreatedOut(inquiry_id=inquiry.id, created_at=inquiry.created_at)
