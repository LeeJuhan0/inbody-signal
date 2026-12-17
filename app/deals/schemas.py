from datetime import datetime
from typing import Annotated
from uuid import UUID

from app.core.schemas import CamelModel, CamelValue, UserRefOut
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
