from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, StringConstraints, field_validator, model_validator

from app.core.schemas import CamelModel, CamelValue, SnakeInput, UserRefOut
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.signals.enums import Tier


class ClaimOut(CamelModel):
    """담당 지정으로 만든 영업 건과 바뀐 단계"""

    deal_id: UUID
    signal_id: UUID
    owner: UserRefOut
    stage: Annotated[DealStage, CamelValue]
    tier: Tier
    tier_reason: str


class DealSignalOut(CamelModel):
    """영업 건의 원 기사"""

    signal_id: UUID
    title: str
    org_name: str | None
    article_url: str


class MeetingOut(CamelModel):
    """미팅이 잡혔는지와 일시"""

    scheduled: bool
    at: datetime | None


class ContactOut(CamelModel):
    """상대 담당자 연락처, 권한 있는 사람만"""

    name: str | None
    email: str | None
    phone: str | None


class DealResultOut(CamelModel):
    """영업 건의 종결 결과"""

    inbody_won: bool
    org_purchased: OrgPurchased
    purchase_route: Annotated[PurchaseRoute, CamelValue]
    bid_notice_no: str | None
    contract_amount_krw: int | None
    note: str | None
    recorded_at: datetime


class DealOut(CamelModel):
    """영업 건 한 건"""

    deal_id: UUID
    signal: DealSignalOut
    owner: UserRefOut
    target_product: str | None
    stage: Annotated[DealStage, CamelValue]
    meeting: MeetingOut
    contact: ContactOut | None
    contact_visible: bool
    result: DealResultOut | None
    created_at: datetime
    updated_at: datetime


class MeetingRequest(CamelModel):
    """미팅이 잡혔는지와 일시 요청"""

    scheduled: bool
    at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _check_at(self) -> Self:
        """잡힌 미팅에만 일시가 있는지 확인"""
        if self.scheduled != (self.at is not None):
            raise ValueError("scheduled 와 at 이 맞지 않습니다")
        return self


class ContactRequest(CamelModel):
    """상대 담당자 연락처 요청"""

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None = None
    email: Annotated[str, StringConstraints(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")] | None = None
    phone: Annotated[str, StringConstraints(max_length=20, pattern=r"^[0-9-]+$")] | None = None

    @model_validator(mode="after")
    def _check_reachable(self) -> Self:
        """이메일과 전화 중 하나 이상 확인"""
        if self.email is None and self.phone is None:
            raise ValueError("email 과 phone 중 하나는 있어야 합니다")
        return self


class DealUpdateRequest(CamelModel):
    """영업 건 수정 요청, 보낸 키만 반영"""

    target_product: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    stage: Annotated[DealStage | None, SnakeInput] = None
    meeting: MeetingRequest | None = None
    contact: ContactRequest | None = None

    @field_validator("stage")
    @classmethod
    def _reject_closed(cls, stage: DealStage | None) -> DealStage | None:
        """종결은 결과 기록으로만 가능"""
        if stage == DealStage.CLOSED:
            raise ValueError("closed 로는 바꿀 수 없습니다")
        return stage
