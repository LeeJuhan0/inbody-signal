from uuid import UUID

from sqlalchemy.orm import Session

from app.auth import repository as auth_repository
from app.core import clock
from app.core.config import get_settings
from app.core.schemas import UserRefOut
from app.deals import repository
from app.deals.exceptions import SignalAlreadyClaimedError
from app.deals.schemas import ClaimOut
from app.signals import repository as signals_repository


def claim_signal(session: Session, user_id: UUID, signal_id: UUID) -> ClaimOut:
    """기사를 로그인 사용자의 담당으로 지정"""
    signal = signals_repository.get_signal_for_update(session, signal_id)
    if signal.deal is not None:
        raise SignalAlreadyClaimedError(signal.deal.owner_id, signal.deal.owner.name)

    owner = auth_repository.get_user(session, user_id)
    signal.deal = repository.save_deal(session, signal.id, owner, clock.now_utc())
    judgment = signal.judge_tier(clock.today_kst(), get_settings().now_window_months)
    return ClaimOut(
        deal_id=signal.deal.id,
        signal_id=signal.id,
        owner=UserRefOut(user_id=owner.id, name=owner.name),
        stage=signal.deal.stage,
        tier=judgment.tier,
        tier_reason=judgment.reason,
    )
