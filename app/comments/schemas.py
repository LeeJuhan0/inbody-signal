from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import StringConstraints

from app.comments.models import Comment
from app.core.schemas import CamelModel, UserRefOut


class CommentRequest(CamelModel):
    """댓글 등록 요청"""

    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class CommentOut(CamelModel):
    """댓글 한 개와 내 것 여부"""

    comment_id: UUID
    author: UserRefOut
    content: str
    created_at: datetime
    mine: bool

    @classmethod
    def of(cls, comment: Comment, author_name: str, viewer_id: UUID) -> Self:
        """댓글과 작성자 이름, 보는 사람으로 조립"""
        return cls(
            comment_id=comment.id,
            author=UserRefOut.of(comment.author_id, author_name),
            content=comment.content,
            created_at=comment.created_at,
            mine=comment.author_id == viewer_id,
        )


class CommentCountOut(CamelModel):
    """기사 한 건의 댓글 수"""

    signal_id: UUID
    count: int

    @classmethod
    def of(cls, signal_id: UUID, count: int) -> Self:
        """기사 id와 댓글 수로 조립"""
        return cls(signal_id=signal_id, count=count)
