from uuid import UUID

from sqlalchemy.orm import Session

from app.admin.schemas import InquiryDetailOut, InquiryListItemOut, InquiryUpdateRequest
from app.auth import repository as auth_repository
from app.core import clock
from app.core.schemas import ListData, PageOut, UserRefOut
from app.inquiries import repository as inquiries_repository
from app.inquiries.enums import InquiryStatus, InquiryType
from app.inquiries.models import Inquiry
from app.signals import utils as signals_utils


def list_inquiries(
    session: Session, inquiry_status: InquiryStatus | None, inquiry_type: InquiryType | None, page: int, size: int
) -> ListData[InquiryListItemOut]:
    """문의함 한 페이지"""
    rows = inquiries_repository.list_inquiries(session, inquiry_status, inquiry_type, (page - 1) * size, size)
    total_items = inquiries_repository.count_inquiries(session, inquiry_status, inquiry_type)
    return ListData(
        items=[
            InquiryListItemOut(
                inquiry_id=inquiry.id,
                type=inquiry.type,
                title=inquiry.title,
                author_name=author_name,
                created_at=inquiry.created_at,
                status=inquiry.status,
            )
            for inquiry, author_name in rows
        ],
        page=PageOut(
            page=page, size=size, total_items=total_items, total_pages=signals_utils.total_pages(total_items, size)
        ),
    )


def get_inquiry(session: Session, inquiry_id: UUID) -> InquiryDetailOut:
    """문의 한 건의 내용과 처리 기록"""
    return _inquiry_out(session, inquiries_repository.get_inquiry(session, inquiry_id))


def update_inquiry(
    session: Session, admin_id: UUID, inquiry_id: UUID, request: InquiryUpdateRequest
) -> InquiryDetailOut:
    """문의의 처리 상태와 내부 메모 고치기"""
    inquiry = inquiries_repository.get_inquiry_for_update(session, inquiry_id)
    if request.status is not None and request.status != inquiry.status:
        is_answered = request.status == InquiryStatus.ANSWERED
        inquiry.status = request.status
        inquiry.answered_at = clock.now_utc() if is_answered else None
        inquiry.answered_by_id = admin_id if is_answered else None
    if "admin_note" in request.model_fields_set:
        inquiry.admin_note = request.admin_note or None
    session.flush()
    return _inquiry_out(session, inquiry)


def _inquiry_out(session: Session, inquiry: Inquiry) -> InquiryDetailOut:
    """문의와 문의자, 처리한 관리자 이름"""
    author = auth_repository.get_user(session, inquiry.author_id)
    answerer = auth_repository.get_user(session, inquiry.answered_by_id) if inquiry.answered_by_id else None
    return InquiryDetailOut(
        inquiry_id=inquiry.id,
        type=inquiry.type,
        title=inquiry.title,
        content=inquiry.content,
        author=UserRefOut(user_id=author.id, name=author.name),
        created_at=inquiry.created_at,
        status=inquiry.status,
        admin_note=inquiry.admin_note,
        answered_at=inquiry.answered_at,
        answered_by=UserRefOut(user_id=answerer.id, name=answerer.name) if answerer else None,
    )
