from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core import ids
from app.core.exceptions import VersionConflictError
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

    def start_edit(self, version: int) -> None:
        """버전을 확인하고 올림"""
        if version != self.version:
            raise VersionConflictError(self.version)

        self.version += 1

    def change_status(self, status: InquiryStatus, admin_id: UUID, now: datetime) -> None:
        """처리 상태 변경, 답변 완료일 때만 처리자와 시각 기록"""
        is_answered = status == InquiryStatus.ANSWERED
        self.status = status
        self.answered_at = now if is_answered else None
        self.answered_by_id = admin_id if is_answered else None

    def set_admin_note(self, admin_note: str | None) -> None:
        """관리자 메모 기록"""
        self.admin_note = admin_note or None

