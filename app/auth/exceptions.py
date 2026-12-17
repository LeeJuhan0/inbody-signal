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

    keeps_changes = True

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ACCOUNT_NOT_ALLOWED",
            message="접근 권한이 없습니다. 운영자에게 문의하세요.",
        )


class AccountInputError(DomainError):
    """계정 생성 입력값 길이 오류, 400"""

    def __init__(self, field: str):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_REQUEST",
            message="요청 형식이 올바르지 않습니다.",
            details={"field": field},
        )


class LoginIdTakenError(DomainError):
    """이미 쓰는 로그인 아이디, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="LOGIN_ID_TAKEN",
            message="이미 사용 중인 아이디입니다.",
        )


class RefreshTokenInvalidError(DomainError):
    """Refresh 토큰 없음 만료 폐기 재사용, 401"""

    keeps_changes = True

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="REFRESH_TOKEN_INVALID",
            message="다시 로그인해 주세요.",
        )


class OriginNotAllowedError(DomainError):
    """허용하지 않은 출처의 쿠키 요청, 403"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            code="FORBIDDEN",
            message="허용되지 않은 요청입니다.",
        )


class LoginIdNotFoundError(DomainError):
    """없는 로그인 아이디, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            code="USER_NOT_FOUND",
            message="없는 아이디입니다.",
        )


class UserNotFoundError(DomainError):
    """없는 사용자, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="USER_NOT_FOUND", message="사용자를 찾을 수 없습니다."
        )


class AdminOnlyError(DomainError):
    """관리자가 아닌 사용자의 관리자 API 호출, 403"""

    def __init__(self):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, code="ADMIN_ONLY", message="관리자만 쓸 수 있습니다.")
