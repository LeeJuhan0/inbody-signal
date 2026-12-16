from datetime import datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.auth.models import User
from app.deals.enums import DealStage
from app.deals.models import Deal, DealStageHistory


def save_deal(session: Session, signal_id: UUID, owner: User, claimed_at: datetime) -> Deal:
    """첫 단계의 영업 건과 단계 진입 기록 저장"""
    deal = Deal(signal_id=signal_id, owner=owner, stage=DealStage.ASSIGNED, stage_changed_at=claimed_at)
    session.add(deal)
    session.flush()
    session.add(DealStageHistory(deal_id=deal.id, stage=deal.stage, entered_at=claimed_at, changed_by_id=owner.id))
    return deal
