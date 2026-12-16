from typing import Annotated
from uuid import UUID

from app.core.schemas import CamelModel, CamelValue, UserRefOut
from app.deals.enums import DealStage
from app.signals.enums import Tier


class ClaimOut(CamelModel):
    """담당 지정으로 만든 영업 건과 바뀐 단계"""

    deal_id: UUID
    signal_id: UUID
    owner: UserRefOut
    stage: Annotated[DealStage, CamelValue]
    tier: Tier
    tier_reason: str
