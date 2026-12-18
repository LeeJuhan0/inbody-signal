from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import User
from app.inquiries.enums import InquiryStatus, InquiryType
from app.inquiries.exceptions import InquiryNotFoundError
from app.inquiries.models import Inquiry


async def save_inquiry(session: AsyncSession, author_id: UUID, inquiry_type: InquiryType, title: str, content: str) -> Inquiry:
    """문의 저장 후 id와 시각 확정"""
    inquiry = Inquiry(author_id=author_id, type=inquiry_type, title=title, content=content)
    session.add(inquiry)
    await session.flush()
    return inquiry


def _with_filters[T: tuple](
    statement: Select[T], inquiry_status: InquiryStatus | None, inquiry_type: InquiryType | None
) -> Select[T]:
    """처리 상태와 문의 종류 조건 붙이기"""
    if inquiry_status is not None:
        statement = statement.where(Inquiry.status == inquiry_status)

    if inquiry_type is not None:
        statement = statement.where(Inquiry.type == inquiry_type)
    return statement


async def list_inquiries(
    session: AsyncSession,
    inquiry_status: InquiryStatus | None,
    inquiry_type: InquiryType | None,
    offset: int,
    limit: int,
) -> list[tuple[Inquiry, str]]:
    """조건에 맞는 문의와 문의자 이름을 최신순으로 한 페이지"""
    statement = select(Inquiry, User.name).join(User, User.id == Inquiry.author_id)
    statement = _with_filters(statement, inquiry_status, inquiry_type)
    statement = statement.order_by(Inquiry.created_at.desc(), Inquiry.id.desc()).offset(offset).limit(limit)
    return [(inquiry, name) for inquiry, name in await session.execute(statement)]


async def count_inquiries(session: AsyncSession, inquiry_status: InquiryStatus | None, inquiry_type: InquiryType | None) -> int:
    """조건에 맞는 문의 수"""
    statement = _with_filters(select(func.count()).select_from(Inquiry), inquiry_status, inquiry_type)
    return await session.scalar(statement) or 0


async def get_inquiry_for_update(session: AsyncSession, inquiry_id: UUID) -> Inquiry:
    """문의 잠금 조회, 없으면 예외"""
    inquiry = (await session.scalars(select(Inquiry).where(Inquiry.id == inquiry_id).with_for_update())).one_or_none()

    if inquiry is None:
        raise InquiryNotFoundError()

    return inquiry


async def get_inquiry(session: AsyncSession, inquiry_id: UUID) -> Inquiry:
    """문의 한 건, 없으면 예외"""
    inquiry = await session.get(Inquiry, inquiry_id)

    if inquiry is None:
        raise InquiryNotFoundError()

    return inquiry


async def count_inquiries_since(session: AsyncSession, author_id: UUID, since: datetime) -> int:
    """사용자가 그 시각 뒤에 보낸 문의 수"""
    statement = select(func.count()).where(Inquiry.author_id == author_id, Inquiry.created_at > since)
    return await session.scalar(statement) or 0
