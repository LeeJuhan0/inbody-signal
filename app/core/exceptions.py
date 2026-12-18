from fastapi import HTTPException, status


class DomainError(HTTPException):
    """도메인 예외 베이스 상태코드 code message"""

    keeps_changes = False

    def __init__(self, status_code: int, code: str, message: str, details: dict[str, object] | None = None):
        super().__init__(status_code=status_code, detail=message)
        self.code = code
        self.message = message
        self.details = details


class UnauthorizedError(DomainError):
    """Access 토큰 없음 또는 검증 실패, 401"""

    def __init__(self):
        super().__init__(status_code=401, code="UNAUTHORIZED", message="로그인이 필요합니다.")


class TokenExpiredError(DomainError):
    """Access 토큰 만료, 401"""

    def __init__(self):
        super().__init__(status_code=401, code="TOKEN_EXPIRED", message="로그인 시간이 만료되었습니다.")


class ForbiddenError(DomainError):
    """본인 것이 아닌 자원에 대한 요청, 403"""

    def __init__(self):
        super().__init__(status_code=403, code="FORBIDDEN", message="권한이 없습니다.")


class VersionConflictError(DomainError):
    """읽은 뒤 다른 요청이 먼저 고친 자원, 409"""

    def __init__(self, current_version: int):
        super().__init__(
            status_code=409,
            code="VERSION_CONFLICT",
            message="다른 사람이 먼저 고쳤습니다. 새로 불러온 뒤 다시 시도해 주세요.",
            details={"currentVersion": current_version},
        )


class RateLimitedError(DomainError):
    """사용자별 분당 상한 초과, 429"""

    def __init__(self):
        super().__init__(
            status_code=429, code="RATE_LIMITED", message="요청이 너무 잦습니다. 잠시 뒤 다시 시도해 주세요."
        )
        self.headers = {"Retry-After": "60"}


class NotFoundError(DomainError):
    """없는 경로, 404"""

    def __init__(self):
        super().__init__(status_code=404, code="NOT_FOUND", message="요청한 경로를 찾을 수 없습니다.")


class SignalNotFoundError(DomainError):
    """없는 기사, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="SIGNAL_NOT_FOUND", message="기사를 찾을 수 없습니다."
        )
