from uuid import UUID

from sqlalchemy.orm import Session

from app.inquiries.enums import InquiryType
from app.inquiries.models import Inquiry


def save_inquiry(session: Session, author_id: UUID, inquiry_type: InquiryType, title: str, content: str) -> Inquiry:
    """문의 저장 후 id와 시각 확정"""
    inquiry = Inquiry(author_id=author_id, type=inquiry_type, title=title, content=content)
    session.add(inquiry)
    session.flush()
    return inquiry
