from fastapi import status

from app.core.exceptions import DomainError


class InvalidCredentialsError(DomainError):
    """아이디 없음 또는 비밀번호 불일치, 401"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_CREDENTIALS",
            message="아이디 또는 비밀번호가 올바르지 않습니다.",
        )


class AccountNotAllowedError(DomainError):
    """접근 허용 판정 탈락 계정, 403"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ACCOUNT_NOT_ALLOWED",
            message="접근 권한이 없습니다. 운영자에게 문의하세요.",
        )
