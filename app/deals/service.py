from uuid import UUID

from sqlalchemy.orm import Session

from app.auth import repository as auth_repository
from app.core import clock
from app.core.config import get_settings
from app.core.schemas import ListData, PageOut, UserRefOut
from app.auth.models import User
from app.deals import repository, utils
from app.deals.enums import DealStage
from app.deals.exceptions import SignalAlreadyClaimedError
from app.deals.models import Deal
from app.deals.schemas import ClaimOut, ContactOut, DealOut, DealResultOut, DealSignalOut, MeetingOut
from app.signals import repository as signals_repository
from app.signals import utils as signals_utils
from app.signals.models import Signal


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


def list_deals(
    session: Session,
    user_id: UUID,
    only_mine: bool,
    stage: DealStage | None,
    is_closed: bool | None,
    page: int,
    size: int,
) -> ListData[DealOut]:
    """팀 전체 또는 내 영업 건 한 페이지"""
    viewer = auth_repository.get_user(session, user_id)
    owner_id = viewer.id if only_mine else None
    rows = repository.list_deals(session, owner_id, stage, is_closed, (page - 1) * size, size)
    total_items = repository.count_deals(session, owner_id, stage, is_closed)
    return ListData(
        items=[_deal_out(deal, signal, org_name, viewer) for deal, signal, org_name in rows],
        page=PageOut(
            page=page, size=size, total_items=total_items, total_pages=signals_utils.total_pages(total_items, size)
        ),
    )


def get_deal(session: Session, user_id: UUID, deal_id: UUID) -> DealOut:
    """영업 건 한 건"""
    viewer = auth_repository.get_user(session, user_id)
    deal, signal, org_name = repository.get_deal_row(session, deal_id)
    return _deal_out(deal, signal, org_name, viewer)


def _deal_out(deal: Deal, signal: Signal, org_name: str | None, viewer: User) -> DealOut:
    """보는 사람의 권한에 맞춘 영업 건 응답"""
    is_private_visible = utils.can_see_private(viewer.id, viewer.role, deal.owner_id)
    has_contact = bool(deal.contact_name or deal.contact_email or deal.contact_phone)
    contact = ContactOut(name=deal.contact_name, email=deal.contact_email, phone=deal.contact_phone)
    return DealOut(
        deal_id=deal.id,
        signal=DealSignalOut(signal_id=signal.id, title=signal.title, org_name=org_name, article_url=signal.article_url),
        owner=UserRefOut(user_id=deal.owner_id, name=deal.owner.name),
        target_product=deal.target_product,
        stage=deal.stage,
        meeting=MeetingOut(scheduled=deal.meeting_at is not None, at=deal.meeting_at),
        contact=contact if is_private_visible and has_contact else None,
        contact_visible=is_private_visible,
        result=_result_out(deal, is_private_visible),
        created_at=deal.created_at,
        updated_at=deal.updated_at,
    )


def _result_out(deal: Deal, is_private_visible: bool) -> DealResultOut | None:
    """종결 결과, 계약 금액은 권한 있는 사람만"""
    result = deal.result
    if result is None:
        return None
    return DealResultOut(
        inbody_won=result.inbody_won,
        org_purchased=result.org_purchased,
        purchase_route=result.purchase_route,
        bid_notice_no=result.bid_notice_no,
        contract_amount_krw=result.contract_amount_krw if is_private_visible else None,
        note=result.note,
        recorded_at=result.updated_at,
    )
