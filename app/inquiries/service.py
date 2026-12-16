from uuid import UUID

from sqlalchemy.orm import Session

from app.inquiries import repository
from app.inquiries.schemas import InquiryCreatedOut, InquiryRequest


def create_inquiry(session: Session, user_id: UUID, request: InquiryRequest) -> InquiryCreatedOut:
    """로그인 사용자의 문의 저장"""
    inquiry = repository.save_inquiry(session, user_id, request.type, request.title, request.content)
    return InquiryCreatedOut(inquiry_id=inquiry.id, created_at=inquiry.created_at)
