from uuid import UUID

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
    """무관도 담당자가 옮긴 것도 아닌 기사, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_NOT_RESTORABLE",
            message="무관이거나 담당자가 옮긴 기사만 되돌릴 수 있습니다.",
        )


class OrganizationNotIdentifiedError(DomainError):
    """기관을 찾지 못한 기사에 부서를 적음, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="ORGANIZATION_NOT_IDENTIFIED",
            message="기관을 확인하지 못한 기사에는 부서를 적을 수 없습니다.",
        )


class CaseNotFoundError(DomainError):
    """없는 참고 사례, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="CASE_NOT_FOUND", message="사례를 찾을 수 없습니다."
        )


class SignalDuplicateError(DomainError):
    """이미 등록된 기사 주소, 409"""

    def __init__(self, signal_id: UUID):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_DUPLICATE",
            message="이미 등록된 기사입니다.",
            details={"signalId": str(signal_id)},
        )


class ArticleFetchFailedError(DomainError):
    """기사 본문을 가져오지 못함, 422"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="ARTICLE_FETCH_FAILED",
            message="기사 본문을 가져오지 못했습니다. 제목과 본문을 직접 넣어 주세요.",
        )


class SignalAlreadyClusteredError(DomainError):
    """이미 같은 묶음인 기사를 묶음, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_ALREADY_CLUSTERED",
            message="이미 같은 묶음에 있는 기사입니다.",
        )


class SignalNotClusteredError(DomainError):
    """묶이지 않은 기사를 묶음에서 뺌, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_NOT_CLUSTERED",
            message="다른 기사와 묶이지 않은 기사입니다.",
        )


class SignalAlreadyInTierError(DomainError):
    """이미 그 단계에 있는 기사를 옮김, 409"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_ALREADY_IN_TIER",
            message="이미 그 단계에 있는 기사입니다.",
        )
