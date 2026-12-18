from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository as auth_repository
from app.auth.models import User
from app.core import clock
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, VersionConflictError
from app.core.schemas import ListData, PageOut, UserRefOut
from app.deals import repository, utils
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.deals.exceptions import (
    BidNoticeNoRequiredError,
    ClosedDealStageError,
    ContactRequiresMeetingError,
    SignalAlreadyClaimedError,
)
from app.deals.models import Deal, DealResult
from app.deals.schemas import (
    ClaimOut,
    ContactOut,
    ContactRequest,
    DealOut,
    DealResultOut,
    DealSignalOut,
    DealUpdateRequest,
    MeetingOut,
    ProfileData,
    ProfileDealOut,
    ProfileStatsOut,
    ResultRecordedOut,
    ResultRequest,
)
from app.signals import repository as signals_repository
from app.signals import utils as signals_utils
from app.signals.enums import EvalLabel, LabelSource
from app.signals.models import Signal, SignalAnalysis, SignalEval


async def claim_signal(session: AsyncSession, user_id: UUID, signal_id: UUID) -> ClaimOut:
    """기사를 로그인 사용자의 담당으로 지정"""
    signal = await signals_repository.get_signal_for_update(session, signal_id)

    if signal.deal is not None:
        raise SignalAlreadyClaimedError(signal.deal.owner_id, signal.deal.owner.name)

    owner = await auth_repository.get_user(session, user_id)
    today = clock.today_kst()
    before = signal.judge_tier(today, get_settings().now_window_months)
    signal.deal = await repository.save_deal(session, signal.id, owner, clock.now_utc(), before.tier, before.lowered_reason)
    judgment = signal.judge_tier(today, get_settings().now_window_months)
    return ClaimOut(
        deal_id=signal.deal.id,
        signal_id=signal.id,
        owner=UserRefOut(user_id=owner.id, name=owner.name),
        stage=signal.deal.stage,
        tier=judgment.tier,
        tier_reason=judgment.reason,
    )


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
    rows = await repository.list_deals(session, owner_id, stage, is_closed, (page - 1) * size, size)
    total_items = await repository.count_deals(session, owner_id, stage, is_closed)
    return ListData(
        items=[_deal_out(deal, signal, analysis, viewer) for deal, signal, analysis in rows],
        page=PageOut(
            page=page, size=size, total_items=total_items, total_pages=signals_utils.total_pages(total_items, size)
        ),
    )


async def get_deal(session: AsyncSession, user_id: UUID, deal_id: UUID) -> DealOut:
    """영업 건 한 건"""
    viewer = await auth_repository.get_user(session, user_id)
    deal, signal, analysis = await repository.get_deal_row(session, deal_id)
    return _deal_out(deal, signal, analysis, viewer)


async def get_profile(session: AsyncSession, user_id: UUID, page: int, size: int) -> ProfileData:
    """담당자의 건수 요약과 담당 기사 한 페이지"""
    user = await auth_repository.get_user(session, user_id)
    total = await repository.count_deals(session, user.id, None, None)
    rows = await repository.list_deals(session, user.id, None, None, (page - 1) * size, size)
    return ProfileData(
        user=UserRefOut(user_id=user.id, name=user.name),
        stats=ProfileStatsOut(
            total=total,
            in_progress=await repository.count_deals(session, user.id, None, False),
            won=await repository.count_won_deals(session, user.id),
        ),
        items=[
            ProfileDealOut(
                signal_id=signal.id,
                deal_id=deal.id,
                title=signal.title,
                org_name=analysis.org_name if analysis else None,
                facility_type=analysis.facility_type if analysis else None,
                stage=deal.stage,
            )
            for deal, signal, analysis in rows
        ],
        page=PageOut(page=page, size=size, total_items=total, total_pages=signals_utils.total_pages(total, size)),
    )


async def update_deal(session: AsyncSession, user_id: UUID, deal_id: UUID, request: DealUpdateRequest) -> DealOut:
    """담당자 본인이 보낸 키만 고치기"""
    deal = await repository.get_deal_for_update(session, deal_id)

    if deal.owner_id != user_id:
        raise ForbiddenError()

    if request.version != deal.version:
        raise VersionConflictError(deal.version)

    deal.version += 1

    if request.stage is not None and request.stage != deal.stage:
        if deal.stage == DealStage.CLOSED:
            raise ClosedDealStageError()

        deal.stage = request.stage
        deal.stage_changed_at = clock.now_utc()
        repository.save_stage_history(session, deal, user_id)

    if "target_product" in request.model_fields_set:
        deal.target_product = request.target_product or None

    if request.meeting is not None:
        deal.meeting_at = request.meeting.at

        if not request.meeting.scheduled:
            _set_contact(deal, None)

    if "contact" in request.model_fields_set:
        if request.contact is not None and deal.meeting_at is None:
            raise ContactRequiresMeetingError()

        _set_contact(deal, request.contact)
    await session.flush()
    return await get_deal(session, user_id, deal_id)


async def record_result(session: AsyncSession, user_id: UUID, deal_id: UUID, request: ResultRequest) -> ResultRecordedOut:
    """결과를 기록해 종결하고 평가 데이터로 환류"""
    deal = await repository.get_deal_for_update(session, deal_id)

    if deal.owner_id != user_id:
        raise ForbiddenError()

    if request.version != deal.version:
        raise VersionConflictError(deal.version)

    deal.version += 1

    if request.purchase_route == PurchaseRoute.BID and request.bid_notice_no is None:
        raise BidNoticeNoRequiredError()

    now = clock.now_utc()

    if deal.stage != DealStage.CLOSED:
        deal.stage = DealStage.CLOSED
        deal.stage_changed_at = now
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
    is_created, label = await _sync_signal_eval(session, deal.signal_id, request)
    return ResultRecordedOut(
        deal_id=deal.id,
        stage=deal.stage,
        result=_result_out(result, True),
        eval_row_created=is_created,
        label=label,
        version=deal.version,
    )


async def _sync_signal_eval(session: AsyncSession, signal_id: UUID, request: ResultRequest) -> tuple[bool, EvalLabel | None]:
    """구매 여부에 맞춰 평가 행을 넣거나 고치거나 지우기"""
    signal_eval = await signals_repository.get_signal_eval(session, signal_id)

    if signal_eval is not None and signal_eval.label_source != LabelSource.DEAL_RESULT:
        return False, signal_eval.label

    if request.org_purchased != OrgPurchased.YES:
        if signal_eval is not None:
            await signals_repository.delete_signal_eval(session, signal_eval)
        return False, None

    if signal_eval is not None:
        signal_eval.purchase_route = request.purchase_route
        signal_eval.bid_notice_no = request.bid_notice_no
        return False, signal_eval.label

    signal = await signals_repository.get_signal_for_update(session, signal_id)
    await signals_repository.save_signal_eval(session, _positive_eval(signal, request))
    return True, EvalLabel.POSITIVE


def _positive_eval(signal: Signal, request: ResultRequest) -> SignalEval:
    """담당자가 구매를 확인한 기사의 양성 평가 행"""
    analysis = signal.analysis
    deal = signal.deal
    return SignalEval(
        signal_id=signal.id,
        article_url=signal.article_url,
        article_title=signal.title,
        published_at=signal.published_at,
        org_name=(analysis.org_name if analysis else None) or "",
        facility_type=analysis.facility_type if analysis else None,
        topic_type=analysis.topic_type if analysis else None,
        label=EvalLabel.POSITIVE,
        bid_notice_no=request.bid_notice_no,
        predicted_tier=deal.claimed_tier if deal else None,
        predicted_lowered_reason=deal.claimed_lowered_reason if deal else None,
        procurement_status=signal.procurement.status if signal.procurement else None,
        confirmed_at=clock.today_kst(),
        purchase_route=request.purchase_route,
        label_source=LabelSource.DEAL_RESULT,
    )


def _set_contact(deal: Deal, contact: ContactRequest | None) -> None:
    """연락처 세 칸을 채우거나 지우기"""
    deal.contact_name = contact.name or None if contact else None
    deal.contact_email = contact.email if contact else None
    deal.contact_phone = contact.phone if contact else None


def _deal_out(deal: Deal, signal: Signal, analysis: SignalAnalysis | None, viewer: User) -> DealOut:
    """보는 사람의 권한에 맞춘 영업 건 응답"""
    is_private_visible = utils.can_see_private(viewer.id, viewer.role, deal.owner_id)
    has_contact = bool(deal.contact_name or deal.contact_email or deal.contact_phone)
    contact = ContactOut(name=deal.contact_name, email=deal.contact_email, phone=deal.contact_phone)
    return DealOut(
        deal_id=deal.id,
        signal=DealSignalOut(
            signal_id=signal.id,
            title=signal.title,
            org_name=analysis.org_name if analysis else None,
            article_url=signal.article_url,
        ),
        owner=UserRefOut(user_id=deal.owner_id, name=deal.owner.name),
        target_product=deal.target_product,
        stage=deal.stage,
        meeting=MeetingOut(scheduled=deal.meeting_at is not None, at=deal.meeting_at),
        contact=contact if is_private_visible and has_contact else None,
        contact_visible=is_private_visible,
        result=_result_out(deal.result, is_private_visible),
        version=deal.version,
        created_at=deal.created_at,
        updated_at=deal.updated_at,
    )


def _result_out(result: DealResult | None, is_private_visible: bool) -> DealResultOut | None:
    """종결 결과, 계약 금액은 권한 있는 사람만"""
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
