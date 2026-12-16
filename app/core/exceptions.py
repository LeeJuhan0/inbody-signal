from fastapi import HTTPException


class DomainError(HTTPException):
    """도메인 예외 베이스 상태코드 code message"""

    def __init__(self, status_code: int, code: str, message: str, details: dict[str, str] | None = None):
        super().__init__(status_code=status_code, detail=message)
        self.code = code
        self.message = message
        self.details = details
