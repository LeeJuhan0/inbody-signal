from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core import ids
from app.core.orm import Base, enum_type
from app.inquiries.enums import InquiryStatus, InquiryType


class Inquiry(Base):
    """담당자가 운영자에게 보낸 문의"""

    __tablename__ = "inquiries"
    __table_args__ = (Index("ix_inquiries_status_created_at", "status", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    type: Mapped[InquiryType] = mapped_column(enum_type(InquiryType, "inquiry_type"))
    title: Mapped[str] = mapped_column(String(100))
    content: Mapped[str] = mapped_column(String(2000))
    status: Mapped[InquiryStatus] = mapped_column(enum_type(InquiryStatus, "inquiry_status"), default=InquiryStatus.OPEN)
    admin_note: Mapped[str | None] = mapped_column(String(1000))
    answered_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    version: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
