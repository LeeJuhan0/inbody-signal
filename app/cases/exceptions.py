from fastapi import status

from app.core.exceptions import DomainError


class CaseNotFoundError(DomainError):
    """없는 참고 사례, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="CASE_NOT_FOUND", message="사례를 찾을 수 없습니다."
        )
