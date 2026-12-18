from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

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


class CommentCountOut(CamelModel):
    """기사 한 건의 댓글 수"""

    signal_id: UUID
    count: int
