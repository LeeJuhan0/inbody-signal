from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median
from uuid import UUID

from sqlalchemy.orm import Session

from app.admin import repository
from app.admin.exceptions import InvalidPeriodError
from app.admin.models import DailySignalStat, DailyUserStat
from app.admin.schemas import (
    InquiryDetailOut,
    InquiryListItemOut,
    AssumptionsOut,
    FacilityRevenueOut,
    ImpactOut,
    InquiryUpdateRequest,
    LeadTimeOut,
    MonthRevenueOut,
    OverviewOut,
    OverviewTierCountsOut,
    PeriodOut,
    RatioOut,
    RepDealOut,
    RepDealsOut,
    RepRowOut,
    RepsOut,
    ResultSummaryOut,
    RevenueOut,
    ScreeningOut,
    StageDatesOut,
)
from app.auth import repository as auth_repository
from app.core import clock
from app.core.config import get_settings
from app.core.schemas import ListData, PageOut, UserRefOut
from app.deals.enums import DealStage
from app.inquiries import repository as inquiries_repository
from app.inquiries.enums import InquiryStatus, InquiryType
from app.inquiries.models import Inquiry
from app.signals import utils as signals_utils
from app.signals.enums import LoweredReason, Tier
from app.signals.models import Signal


def list_inquiries(
    session: Session, inquiry_status: InquiryStatus | None, inquiry_type: InquiryType | None, page: int, size: int
) -> ListData[InquiryListItemOut]:
    """문의함 한 페이지"""
    rows = inquiries_repository.list_inquiries(session, inquiry_status, inquiry_type, (page - 1) * size, size)
    total_items = inquiries_repository.count_inquiries(session, inquiry_status, inquiry_type)
    return ListData(
        items=[
            InquiryListItemOut(
                inquiry_id=inquiry.id,
                type=inquiry.type,
                title=inquiry.title,
                author_name=author_name,
                created_at=inquiry.created_at,
                status=inquiry.status,
            )
            for inquiry, author_name in rows
        ],
        page=PageOut(
            page=page, size=size, total_items=total_items, total_pages=signals_utils.total_pages(total_items, size)
        ),
    )


def get_inquiry(session: Session, inquiry_id: UUID) -> InquiryDetailOut:
    """문의 한 건의 내용과 처리 기록"""
    return _inquiry_out(session, inquiries_repository.get_inquiry(session, inquiry_id))


def update_inquiry(
    session: Session, admin_id: UUID, inquiry_id: UUID, request: InquiryUpdateRequest
) -> InquiryDetailOut:
    """문의의 처리 상태와 내부 메모 고치기"""
    inquiry = inquiries_repository.get_inquiry_for_update(session, inquiry_id)
    if request.status is not None and request.status != inquiry.status:
        is_answered = request.status == InquiryStatus.ANSWERED
        inquiry.status = request.status
        inquiry.answered_at = clock.now_utc() if is_answered else None
        inquiry.answered_by_id = admin_id if is_answered else None
    if "admin_note" in request.model_fields_set:
        inquiry.admin_note = request.admin_note or None
    session.flush()
    return _inquiry_out(session, inquiry)


def _inquiry_out(session: Session, inquiry: Inquiry) -> InquiryDetailOut:
    """문의와 문의자, 처리한 관리자 이름"""
    author = auth_repository.get_user(session, inquiry.author_id)
    answerer = auth_repository.get_user(session, inquiry.answered_by_id) if inquiry.answered_by_id else None
    return InquiryDetailOut(
        inquiry_id=inquiry.id,
        type=inquiry.type,
        title=inquiry.title,
        content=inquiry.content,
        author=UserRefOut(user_id=author.id, name=author.name),
        created_at=inquiry.created_at,
        status=inquiry.status,
        admin_note=inquiry.admin_note,
        answered_at=inquiry.answered_at,
        answered_by=UserRefOut(user_id=answerer.id, name=answerer.name) if answerer else None,
    )


_DEFAULT_PERIOD_DAYS = 90
_TIER_COLUMNS = {
    (Tier.NOW, None): "now_count",
    (Tier.WATCH, None): "watch_count",
    (Tier.LOWERED, LoweredReason.IRRELEVANT): "lowered_irrelevant_count",
    (Tier.LOWERED, LoweredReason.ALREADY_ORDERED): "lowered_ordered_count",
    (Tier.LOWERED, LoweredReason.POST_OPENING): "lowered_post_count",
}


def aggregate_stats(session: Session, days: int) -> int:
    """오늘까지 최근 며칠의 일별 통계를 다시 계산"""
    last_day = clock.today_kst()
    first_day = last_day - timedelta(days=days - 1)
    start = clock.kst_day_start(first_day)
    end = clock.kst_day_start(last_day + timedelta(days=1))

    signal_counts: dict[date, Counter[str]] = defaultdict(Counter)
    for signal in repository.list_signals_created(session, start, end):
        day = clock.kst_date(signal.created_at)
        signal_counts[day]["collected_count"] += 1
        signal_counts[day][_TIER_COLUMNS[_first_judgment(signal, day)]] += 1
    for restored_at in repository.list_restore_times(session, start, end):
        signal_counts[clock.kst_date(restored_at)]["restored_count"] += 1
    for asked_at in repository.list_inquiry_times(session, start, end):
        signal_counts[clock.kst_date(asked_at)]["inquiry_count"] += 1

    user_counts: dict[tuple[date, UUID], Counter[str]] = defaultdict(Counter)
    for owner_id, claimed_at in repository.list_claims(session, start, end):
        user_counts[clock.kst_date(claimed_at), owner_id]["claimed_count"] += 1
    for user_id, changed_at in repository.list_stage_changes(session, start, end):
        user_counts[clock.kst_date(changed_at), user_id]["stage_change_count"] += 1
    for owner_id, closed_at, is_won, amount in repository.list_closings(session, start, end):
        counts = user_counts[clock.kst_date(closed_at), owner_id]
        counts["closed_count"] += 1
        counts["won_count"] += int(is_won)
        counts["contract_amount_krw"] += (amount or 0) if is_won else 0

    all_days = [first_day + timedelta(days=offset) for offset in range(days)]
    repository.replace_stats(
        session,
        first_day,
        last_day,
        [DailySignalStat(stat_date=day, **signal_counts[day]) for day in all_days],
        [DailyUserStat(stat_date=day, user_id=user_id, **counts) for (day, user_id), counts in user_counts.items()],
    )
    return days


def _first_judgment(signal: Signal, created_day: date) -> tuple[Tier, LoweredReason | None]:
    """올라온 당시에 가까운 판정, 맡은 건은 지정 직전 값"""
    if signal.deal is not None and signal.deal.claimed_tier is not None:
        return signal.deal.claimed_tier, signal.deal.claimed_lowered_reason
    judgment = signal.judge_tier(created_day, get_settings().now_window_months)
    return judgment.tier, judgment.lowered_reason


def resolve_period(first_day: date | None, last_day: date | None) -> tuple[date, date]:
    """빈 쪽을 기본 90일로 채우고 순서 확인"""
    last = last_day or clock.today_kst()
    first = first_day or last - timedelta(days=_DEFAULT_PERIOD_DAYS - 1)
    if first > last:
        raise InvalidPeriodError()
    return first, last


def get_overview(session: Session, first_day: date | None, last_day: date | None) -> OverviewOut:
    """기간의 일별 통계를 더한 대시보드 머리 숫자"""
    first, last = resolve_period(first_day, last_day)
    collected, now, watch, lowered = repository.sum_signal_stats(session, first, last)
    claimed, closed, won, amount = repository.sum_user_stats(session, first, last)
    return OverviewOut(
        period=PeriodOut(from_=first, to=last),
        stats_updated_at=repository.get_stats_updated_at(session),
        collected_count=collected,
        tier_counts=OverviewTierCountsOut(now=now, watch=watch, lowered=lowered),
        claimed_count=claimed,
        closed_count=closed,
        open_inquiry_count=repository.count_open_inquiries(session),
        won_count=won,
        contract_amount_krw=amount,
    )


def list_reps(session: Session, first_day: date | None, last_day: date | None) -> RepsOut:
    """담당 건이 있는 사람마다 한 줄인 처리 현황"""
    first, last = resolve_period(first_day, last_day)
    stale_days = get_settings().stale_days
    stale_before = clock.now_utc() - timedelta(days=stale_days)
    sums = repository.sum_user_stats_by_user(session, first, last)
    by_owner: dict[UUID, list[repository.DealFact]] = defaultdict(list)
    for fact in repository.list_deal_facts(session):
        by_owner[fact[0].owner_id].append(fact)

    rows = []
    for owner_id, facts in by_owner.items():
        claimed, closed, won, amount = sums.get(owner_id, (0, 0, 0, 0))
        in_period = [fact for fact in facts if first <= clock.kst_date(fact[0].created_at) <= last]
        open_deals = [deal for deal, *_ in facts if deal.stage != DealStage.CLOSED]
        rows.append(
            RepRowOut(
                user_id=owner_id,
                name=facts[0][1],
                claimed_count=claimed,
                open_count=len(open_deals),
                closed_count=closed,
                won_count=won,
                median_days_to_claim=_median(
                    [(clock.kst_date(deal.created_at) - clock.kst_date(signal.created_at)).days for deal, _, signal, *_ in in_period]
                ),
                median_days_to_close=_median(
                    [
                        (clock.kst_date(result.created_at) - clock.kst_date(deal.created_at)).days
                        for deal, _, _, _, _, result in in_period
                        if result is not None
                    ]
                ),
                median_lead_days=_median(_lead_days(in_period)),
                stale_count=sum(deal.stage_changed_at < stale_before for deal in open_deals),
                contract_amount_krw=amount,
            )
        )
    rows.sort(key=lambda row: (-row.claimed_count, row.user_id))
    return RepsOut(
        period=PeriodOut(from_=first, to=last),
        stats_updated_at=repository.get_stats_updated_at(session),
        stale_days=stale_days,
        rows=rows,
    )


def _median(values: list[int]) -> float | None:
    """중앙값, 대상이 없으면 값 없음"""
    return float(median(values)) if values else None


def _lead_days(facts: list[repository.DealFact]) -> list[int]:
    """공고가 확인된 건의 공고일 빼기 담당 지정일"""
    return [
        (notice_date - clock.kst_date(deal.created_at)).days
        for deal, _, _, _, notice_date, _ in facts
        if notice_date is not None
    ]


def list_rep_deals(session: Session, user_id: UUID, page: int, size: int) -> RepDealsOut:
    """한 담당자의 영업 건과 단계별 진입일 한 페이지"""
    user = auth_repository.get_user(session, user_id)
    facts = repository.list_owner_deal_facts(session, user.id, (page - 1) * size, size)
    total_items = repository.count_owner_deals(session, user.id)
    stage_dates: dict[UUID, dict[str, date]] = defaultdict(dict)
    for deal_id, stage, entered_at in repository.list_stage_entries(session, [fact[0].id for fact in facts]):
        stage_dates[deal_id].setdefault(stage.value, clock.kst_date(entered_at))
    return RepDealsOut(
        user=UserRefOut(user_id=user.id, name=user.name),
        items=[
            RepDealOut(
                deal_id=deal.id,
                signal_title=signal.title,
                org_name=analysis.org_name if analysis else None,
                published_at=signal.published_at,
                claimed_at=deal.created_at,
                stage_dates=StageDatesOut(**stage_dates[deal.id]),
                closed_at=result.created_at if result else None,
                notice_date=notice_date,
                lead_days=(notice_date - clock.kst_date(deal.created_at)).days if notice_date else None,
                result=ResultSummaryOut(
                    inbody_won=result.inbody_won,
                    org_purchased=result.org_purchased,
                    purchase_route=result.purchase_route,
                )
                if result
                else None,
                contract_amount_krw=result.contract_amount_krw if result and result.inbody_won else None,
            )
            for deal, _, signal, analysis, notice_date, result in facts
        ],
        page=PageOut(
            page=page, size=size, total_items=total_items, total_pages=signals_utils.total_pages(total_items, size)
        ),
    )


def get_impact(session: Session, first_day: date | None, last_day: date | None) -> ImpactOut:
    """공고보다 앞선 정도, 절약 시간 추정, 기록된 계약 금액"""
    first, last = resolve_period(first_day, last_day)
    facts = repository.list_deal_facts(session)
    lead_days = _lead_days([fact for fact in facts if first <= clock.kst_date(fact[0].created_at) <= last])
    before_notice = sum(days > 0 for days in lead_days)
    lowered_count = repository.sum_signal_stats(session, first, last)[3]
    minutes_per_article = get_settings().minutes_per_article
    won_count, amount = repository.sum_user_stats(session, first, last)[2:]

    by_facility: dict[str | None, list[int]] = defaultdict(list)
    by_month: dict[str, list[int]] = defaultdict(list)
    for _, _, _, analysis, _, result in facts:
        if result is None or not result.inbody_won or not first <= clock.kst_date(result.created_at) <= last:
            continue
        by_facility[analysis.facility_type if analysis else None].append(result.contract_amount_krw or 0)
        by_month[clock.kst_date(result.created_at).strftime("%Y-%m")].append(result.contract_amount_krw or 0)
    return ImpactOut(
        period=PeriodOut(from_=first, to=last),
        stats_updated_at=repository.get_stats_updated_at(session),
        lead_time=LeadTimeOut(
            median_lead_days=_median(lead_days),
            deals_before_notice=RatioOut(
                value=round(before_notice / len(lead_days), 3) if lead_days else None,
                count=before_notice,
                total=len(lead_days),
            ),
        ),
        screening=ScreeningOut(
            lowered_count=lowered_count,
            estimated_minutes_saved=lowered_count * minutes_per_article,
            formula="loweredCount × minutesPerArticle",
            assumptions=AssumptionsOut(minutes_per_article=minutes_per_article),
        ),
        revenue=RevenueOut(
            won_count=won_count,
            contract_amount_krw=amount,
            by_facility_type=[
                FacilityRevenueOut(facility_type=facility_type, won_count=len(amounts), contract_amount_krw=sum(amounts))
                for facility_type, amounts in sorted(by_facility.items(), key=lambda item: item[0] or "")
            ],
            by_month=[
                MonthRevenueOut(month=month, won_count=len(amounts), contract_amount_krw=sum(amounts))
                for month, amounts in sorted(by_month.items())
            ],
        ),
    )
