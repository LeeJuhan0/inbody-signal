from dataclasses import replace
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository as auth_repository
from app.cases import service as cases_service
from app.core import clock
from app.core.config import get_settings
from app.core.schemas import ItemsData, ListData
from app.deals import repository, utils
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.deals.exceptions import (
    BidNoticeNoRequiredError,
    SignalAlreadyClaimedError,
)
from app.deals.models import Deal
from app.deals.schemas import (
    SignalOwnerOut,
    ClaimOut,
    DealOut,
    DealUpdateRequest,
    ProfileData,
    ProfileDealOut,
    ProfileStatsOut,
    ResultRecordedOut,
    ResultRequest,
)
from app.feed import repository as feed_repository
from app.feed.enums import EvalLabel
from app.feed.models import Signal


async def claim_signal(session: AsyncSession, user_id: UUID, signal_id: UUID) -> ClaimOut:
    """기사를 로그인 사용자의 담당으로 지정"""
    signal = await feed_repository.get_signal_for_update(session, signal_id)

    claimed = await repository.find_deal_of_signal(session, signal_id)

    if claimed is not None:
        raise SignalAlreadyClaimedError(claimed.owner_id, (await auth_repository.get_user(session, claimed.owner_id)).name)

    owner = await auth_repository.get_user(session, user_id)
    today = clock.today_kst()
    facts = await feed_repository.get_tier_facts(session, signal_id)
    before = signal.judge_tier(today, get_settings().now_window_months, facts)
    deal = await repository.save_deal(session, signal.id, owner.id, clock.now_utc(), before.tier, before.lowered_reason)
    judgment = signal.judge_tier(today, get_settings().now_window_months, replace(facts, owner_name=owner.name))
    return ClaimOut.of(deal, signal, owner, judgment.tier, judgment.reason)


async def list_signal_owners(session: AsyncSession, signal_ids: list[UUID]) -> ItemsData[SignalOwnerOut]:
    """담당자가 있는 기사의 담당자"""
    deals = await repository.list_deals_of_signals(session, signal_ids)
    names = await _owner_names(session, deals)
    return ItemsData.of([SignalOwnerOut.of(deal, names[deal.owner_id]) for deal in deals])


async def _owner_names(session: AsyncSession, deals: list[Deal]) -> dict[UUID, str]:
    """영업 건들의 담당자 이름을 id 로 찾기"""
    owners = await auth_repository.list_users(session, [deal.owner_id for deal in deals])
    return {owner.id: owner.name for owner in owners}


async def _signals(session: AsyncSession, deals: list[Deal]) -> dict[UUID, Signal]:
    """영업 건들의 원 기사를 id 로 찾기"""
    signals = await feed_repository.list_signals(session, [deal.signal_id for deal in deals])
    return {signal.id: signal for signal in signals}


async def list_deals(
    session: AsyncSession,
    user_id: UUID,
    only_mine: bool,
    stage: DealStage | None,
    is_closed: bool | None,
    page: int,
    size: int,
) -> ListData[DealOut]:
    """팀 전체 또는 내 영업 건 한 페이지"""
    viewer = await auth_repository.get_user(session, user_id)
    owner_id = viewer.id if only_mine else None
    deals = await repository.list_deals(session, owner_id, stage, is_closed, (page - 1) * size, size)
    total_items = await repository.count_deals(session, owner_id, stage, is_closed)
    signals, names = await _signals(session, deals), await _owner_names(session, deals)
    items = [
        DealOut.of(
            deal,
            signals[deal.signal_id],
            signals[deal.signal_id].analysis,
            names[deal.owner_id],
            utils.can_see_private(viewer.id, viewer.role, deal.owner_id),
        )
        for deal in deals
    ]
    return ListData.of(items, page, size, total_items)


async def get_deal(session: AsyncSession, user_id: UUID, deal_id: UUID) -> DealOut:
    """영업 건 한 건"""
    viewer = await auth_repository.get_user(session, user_id)
    deal = await repository.get_deal(session, deal_id)
    signal = (await _signals(session, [deal]))[deal.signal_id]
    owner_name = (await _owner_names(session, [deal]))[deal.owner_id]
    is_private_visible = utils.can_see_private(viewer.id, viewer.role, deal.owner_id)
    return DealOut.of(deal, signal, signal.analysis, owner_name, is_private_visible)


async def get_profile(session: AsyncSession, user_id: UUID, page: int, size: int) -> ProfileData:
    """담당자의 건수 요약과 담당 기사 한 페이지"""
    user = await auth_repository.get_user(session, user_id)
    total = await repository.count_deals(session, user.id, None, None)
    deals = await repository.list_deals(session, user.id, None, None, (page - 1) * size, size)
    signals = await _signals(session, deals)
    stats = ProfileStatsOut.of(
        total,
        await repository.count_deals(session, user.id, None, False),
        await repository.count_won_deals(session, user.id),
    )
    items = [ProfileDealOut.of(deal, signals[deal.signal_id], signals[deal.signal_id].analysis) for deal in deals]
    return ProfileData.of(user, stats, items, page, size)


async def update_deal(session: AsyncSession, user_id: UUID, deal_id: UUID, request: DealUpdateRequest) -> DealOut:
    """담당자 본인이 보낸 키만 고치기"""
    deal = await repository.get_deal_for_update(session, deal_id)
    deal.start_edit(user_id, request.version)

    if request.stage is not None and deal.change_stage(request.stage, clock.now_utc()):
        repository.save_stage_history(session, deal, user_id)

    if "target_product" in request.model_fields_set:
        deal.set_target_product(request.target_product)

    if request.meeting is not None:
        deal.set_meeting(request.meeting.at, request.meeting.scheduled)

    if "contact" in request.model_fields_set:
        if request.contact is None:
            deal.clear_contact()
        else:
            deal.set_contact(request.contact.name, request.contact.email, request.contact.phone)

    await session.flush()
    return await get_deal(session, user_id, deal_id)


async def record_result(session: AsyncSession, user_id: UUID, deal_id: UUID, request: ResultRequest) -> ResultRecordedOut:
    """결과를 기록해 종결하고 평가 데이터로 환류"""
    deal = await repository.get_deal_for_update(session, deal_id)
    deal.start_edit(user_id, request.version)

    if request.purchase_route == PurchaseRoute.BID and request.bid_notice_no is None:
        raise BidNoticeNoRequiredError()

    now = clock.now_utc()

    if deal.change_stage(DealStage.CLOSED, now):
        repository.save_stage_history(session, deal, user_id)

    result = await repository.save_result(
        session,
        deal.id,
        request.inbody_won,
        request.org_purchased,
        request.purchase_route,
        request.bid_notice_no,
        request.contract_amount_krw,
        request.note or None,
        now,
    )
    is_created, label = await _sync_signal_eval(session, deal, request)
    return ResultRecordedOut.of(deal, result, True, is_created, label)


async def _sync_signal_eval(session: AsyncSession, deal: Deal, request: ResultRequest) -> tuple[bool, EvalLabel | None]:
    """구매 여부와 원 기사 값을 평가 데이터에 넘김"""
    signal = await feed_repository.get_signal_for_update(session, deal.signal_id)
    facts = await feed_repository.get_tier_facts(session, deal.signal_id)
    analysis = signal.analysis
    return await cases_service.sync_purchase_eval(
        session,
        signal.id,
        request.org_purchased == OrgPurchased.YES,
        request.purchase_route,
        request.bid_notice_no,
        {
            "article_url": signal.article_url,
            "article_title": signal.title,
            "published_at": signal.published_at,
            "org_name": (analysis.org_name if analysis else None) or "",
            "facility_type": analysis.facility_type if analysis else None,
            "topic_type": analysis.topic_type if analysis else None,
            "predicted_tier": deal.claimed_tier,
            "predicted_lowered_reason": deal.claimed_lowered_reason,
            "procurement_status": facts.procurement_status,
        },
    )
