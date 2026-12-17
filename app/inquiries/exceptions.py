from fastapi import status

from app.core.exceptions import DomainError


class InquiryNotFoundError(DomainError):
    """없는 문의, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="INQUIRY_NOT_FOUND", message="문의를 찾을 수 없습니다."
        )
