from uuid import UUID

from sqlalchemy import ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import User
from app.core import ids
from app.core.orm import Base


class Comment(Base):
    """기사에 달린 댓글"""

    __tablename__ = "comments"
    __table_args__ = (Index("ix_comments_signal_id_created_at", "signal_id", "created_at"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    signal_id: Mapped[UUID] = mapped_column(ForeignKey("signals.id"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    content: Mapped[str] = mapped_column(String(1000))

    author: Mapped[User] = relationship(lazy="raise")
