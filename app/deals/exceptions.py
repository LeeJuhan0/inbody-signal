from uuid import UUID

from fastapi import status

from app.core.exceptions import DomainError


class SignalAlreadyClaimedError(DomainError):
    """이미 담당자가 있는 기사, 409"""

    def __init__(self, owner_id: UUID, owner_name: str):
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            code="SIGNAL_ALREADY_CLAIMED",
            message="이미 담당자가 있는 기사입니다.",
            details={"owner": {"userId": str(owner_id), "name": owner_name}},
        )


class DealNotFoundError(DomainError):
    """없는 영업 건, 404"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND, code="DEAL_NOT_FOUND", message="영업 건을 찾을 수 없습니다."
        )


class ClosedDealStageError(DomainError):
    """종결된 건의 단계 변경, 400"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_REQUEST",
            message="결과가 입력된 건은 단계를 바꿀 수 없습니다.",
            details={"field": "stage"},
        )


class ContactRequiresMeetingError(DomainError):
    """미팅이 잡히지 않은 건의 연락처 입력, 400"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="CONTACT_REQUIRES_MEETING",
            message="미팅이 잡힌 건에만 연락처를 적을 수 있습니다.",
        )


class BidNoticeNoRequiredError(DomainError):
    """입찰 구매인데 공고번호 없음, 400"""

    def __init__(self):
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="BID_NOTICE_NO_REQUIRED",
            message="입찰로 구매했으면 나라장터 공고번호가 필요합니다.",
            details={"field": "bidNoticeNo"},
        )
