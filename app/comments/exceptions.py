from fastapi import status

from app.core.exceptions import DomainError


class CommentNotFoundError(DomainError):
    """없거나 이미 지운 댓글, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="COMMENT_NOT_FOUND", message="댓글을 찾을 수 없습니다."
        )


class SignalNotFoundError(DomainError):
    """댓글을 달 기사 없음, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="SIGNAL_NOT_FOUND", message="기사를 찾을 수 없습니다."
        )
