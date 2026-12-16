from fastapi import status

from app.core.exceptions import DomainError


class SignalNotFoundError(DomainError):
    """없는 기사, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="SIGNAL_NOT_FOUND", message="기사를 찾을 수 없습니다."
        )


class CommentNotFoundError(DomainError):
    """없거나 이미 지운 댓글, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="COMMENT_NOT_FOUND", message="댓글을 찾을 수 없습니다."
        )


class SignalNotRestorableError(DomainError):
    """무관으로 내려간 기사가 아님, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_NOT_RESTORABLE",
            message="무관으로 내려간 기사만 되돌릴 수 있습니다.",
        )
