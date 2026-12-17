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
