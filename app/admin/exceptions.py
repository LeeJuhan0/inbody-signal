from fastapi import status

from app.core.exceptions import DomainError


class InvalidPeriodError(DomainError):
    """시작일이 종료일보다 늦은 기간, 400"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_REQUEST",
            message="기간의 시작일이 종료일보다 늦습니다.",
            details={"field": "from"},
        )
