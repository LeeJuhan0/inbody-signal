from collections import Counter, defaultdict
from datetime import date, timedelta
from statistics import median
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import repository, utils
from app.admin.exceptions import InvalidPeriodError
from app.admin.models import DailySignalStat, DailyUserStat, EvalFact
from app.admin.schemas import (
    InquiryDetailOut,
    InquiryListItemOut,
    ClusteringOut,
    IngestFailureOut,
    IngestOut,
    IngestRecentOut,
    DatasetOut,
    EvaluationOut,
    FacilityRevenueOut,
    ImpactOut,
    InquiryUpdateRequest,
    LeadTimeOut,
    MissedPreArticlesOut,
    MonthRevenueOut,
    OverviewOut,
    ProcurementMatchOut,
    RatioOut,
    RepDealOut,
    RepDealsOut,
    RepRowOut,
    RepsOut,
    RevenueOut,
    RuleErrorOut,
    RuleErrorsOut,
    RuleFilterOut,
    ScreeningOut,
    SimilarityOut,
    SimilarityRunOut,
    TopicLabelCountsOut,
)
from app.auth import repository as auth_repository
from app.bids.enums import ProcurementStatus
from app.core import clock
from app.core.config import get_settings
from app.core.schemas import ListData
from app.deals import repository as deals_repository
from app.deals.enums import DealStage
from app.deals.models import Deal
from app.inquiries import repository as inquiries_repository
from app.inquiries.enums import InquiryStatus, InquiryType
from app.inquiries.models import Inquiry
from app.feed import repository as feed_repository
from app.feed import utils as feed_utils
from app.feed.enums import EvalLabel, LabelSource, LoweredReason, Tier, TopicType
from app.feed.models import Signal, TierFacts


async def list_inquiries(
    session: AsyncSession, inquiry_status: InquiryStatus | None, inquiry_type: InquiryType | None, page: int, size: int
) -> ListData[InquiryListItemOut]:
    """문의함 한 페이지"""
    rows = await inquiries_repository.list_inquiries(session, inquiry_status, inquiry_type, (page - 1) * size, size)
    total_items = await inquiries_repository.count_inquiries(session, inquiry_status, inquiry_type)
    return ListData.of(
        [InquiryListItemOut.of(inquiry, author_name) for inquiry, author_name in rows], page, size, total_items
    )


async def get_inquiry(session: AsyncSession, inquiry_id: UUID) -> InquiryDetailOut:
    """문의 한 건의 내용과 처리 기록"""
    return await _inquiry_out(session, await inquiries_repository.get_inquiry(session, inquiry_id))


async def update_inquiry(
    session: AsyncSession, admin_id: UUID, inquiry_id: UUID, request: InquiryUpdateRequest
) -> InquiryDetailOut:
    """문의의 처리 상태와 내부 메모 고치기"""
    inquiry = await inquiries_repository.get_inquiry_for_update(session, inquiry_id)

    inquiry.start_edit(request.version)

    if request.status is not None and request.status != inquiry.status:
        inquiry.change_status(request.status, admin_id, clock.now_utc())

    if "admin_note" in request.model_fields_set:
        inquiry.set_admin_note(request.admin_note)

    await session.flush()
    return await _inquiry_out(session, inquiry)


async def _inquiry_out(session: AsyncSession, inquiry: Inquiry) -> InquiryDetailOut:
    """문의와 문의자, 처리한 관리자 이름"""
    author = await auth_repository.get_user(session, inquiry.author_id)
    answerer = await auth_repository.get_user(session, inquiry.answered_by_id) if inquiry.answered_by_id else None
    return InquiryDetailOut.of(inquiry, author, answerer)


_DEFAULT_PERIOD_DAYS = 90
_TIER_COLUMNS = {
    (Tier.NOW, None): "now_count",
    (Tier.WATCH, None): "watch_count",
    (Tier.LOWERED, LoweredReason.IRRELEVANT): "lowered_irrelevant_count",
    (Tier.LOWERED, LoweredReason.ALREADY_ORDERED): "lowered_ordered_count",
    (Tier.LOWERED, LoweredReason.POST_OPENING): "lowered_post_count",
}


async def aggregate_stats(session: AsyncSession, days: int) -> int:
    """오늘까지 최근 며칠의 일별 통계를 다시 계산"""
    last_day = clock.today_kst()
    first_day = last_day - timedelta(days=days - 1)
    start = clock.kst_day_start(first_day)
    end = clock.kst_day_start(last_day + timedelta(days=1))

    signal_counts: dict[date, Counter[str]] = defaultdict(Counter)
    signals = await repository.list_signals_created(session, start, end)
    signal_ids = [signal.id for signal in signals]
    facts = await feed_repository.list_tier_facts(session, signal_ids)
    deals = {deal.signal_id: deal for deal in await deals_repository.list_deals_of_signals(session, signal_ids)}
    for signal in signals:
        day = clock.kst_date(signal.created_at)
        signal_counts[day]["collected_count"] += 1
        signal_counts[day][_TIER_COLUMNS[_first_judgment(signal, deals.get(signal.id), facts[signal.id], day)]] += 1
    for restored_at in await repository.list_restore_times(session, start, end):
        signal_counts[clock.kst_date(restored_at)]["restored_count"] += 1
    for asked_at in await repository.list_inquiry_times(session, start, end):
        signal_counts[clock.kst_date(asked_at)]["inquiry_count"] += 1

    user_counts: dict[tuple[date, UUID], Counter[str]] = defaultdict(Counter)
    for owner_id, claimed_at in await repository.list_claims(session, start, end):
        user_counts[clock.kst_date(claimed_at), owner_id]["claimed_count"] += 1
    for user_id, changed_at in await repository.list_stage_changes(session, start, end):
        user_counts[clock.kst_date(changed_at), user_id]["stage_change_count"] += 1
    for owner_id, closed_at, is_won, amount in await repository.list_closings(session, start, end):
        counts = user_counts[clock.kst_date(closed_at), owner_id]
        counts["closed_count"] += 1
        counts["won_count"] += int(is_won)
        counts["contract_amount_krw"] += (amount or 0) if is_won else 0

    all_days = [first_day + timedelta(days=offset) for offset in range(days)]
    await repository.replace_stats(
        session,
        first_day,
        last_day,
        [DailySignalStat(stat_date=day, **signal_counts[day]) for day in all_days],
        [DailyUserStat(stat_date=day, user_id=user_id, **counts) for (day, user_id), counts in user_counts.items()],
    )
    return days


def _first_judgment(
    signal: Signal, deal: Deal | None, facts: TierFacts, created_day: date
) -> tuple[Tier, LoweredReason | None]:
    """올라온 당시에 가까운 판정, 맡은 건은 지정 직전 값"""
    if deal is not None and deal.claimed_tier is not None:
        return deal.claimed_tier, deal.claimed_lowered_reason

    judgment = signal.judge_tier(created_day, get_settings().now_window_months, facts)
    return judgment.tier, judgment.lowered_reason


def resolve_period(first_day: date | None, last_day: date | None) -> tuple[date, date]:
    """빈 쪽을 기본 90일로 채우고 순서 확인"""
    last = last_day or clock.today_kst()
    first = first_day or last - timedelta(days=_DEFAULT_PERIOD_DAYS - 1)

    if first > last:
        raise InvalidPeriodError()

    return first, last


async def get_overview(session: AsyncSession, first_day: date | None, last_day: date | None) -> OverviewOut:
    """기간의 일별 통계를 더한 대시보드 머리 숫자"""
    first, last = resolve_period(first_day, last_day)
    signal_sums = await repository.sum_signal_stats(session, first, last)
    user_sums = await repository.sum_user_stats(session, first, last)
    return OverviewOut.of(
        first,
        last,
        await repository.get_stats_updated_at(session),
        signal_sums,
        user_sums,
        await repository.count_open_inquiries(session),
    )


async def list_reps(session: AsyncSession, first_day: date | None, last_day: date | None) -> RepsOut:
    """담당 건이 있는 사람마다 한 줄인 처리 현황"""
    first, last = resolve_period(first_day, last_day)
    stale_days = get_settings().stale_days
    stale_before = clock.now_utc() - timedelta(days=stale_days)
    sums = await repository.sum_user_stats_by_user(session, first, last)
    by_owner: dict[UUID, list[repository.DealFact]] = defaultdict(list)
    for fact in await repository.list_deal_facts(session):
        by_owner[fact[0].owner_id].append(fact)

    rows = []
    for owner_id, facts in by_owner.items():
        in_period = [fact for fact in facts if first <= clock.kst_date(fact[0].created_at) <= last]
        open_deals = [deal for deal, *_ in facts if deal.stage != DealStage.CLOSED]
        rows.append(
            RepRowOut.of(
                owner_id,
                facts[0][1],
                sums.get(owner_id, (0, 0, 0, 0)),
                len(open_deals),
                _median(
                    [(clock.kst_date(deal.created_at) - clock.kst_date(signal.created_at)).days for deal, _, signal, *_ in in_period]
                ),
                _median(
                    [
                        (clock.kst_date(result.created_at) - clock.kst_date(deal.created_at)).days
                        for deal, _, _, _, _, result in in_period
                        if result is not None
                    ]
                ),
                _median(_lead_days(in_period)),
                sum(deal.stage_changed_at < stale_before for deal in open_deals),
            )
        )
    rows.sort(key=lambda row: (-row.claimed_count, row.user_id))
    return RepsOut.of(first, last, await repository.get_stats_updated_at(session), stale_days, rows)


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


async def list_rep_deals(session: AsyncSession, user_id: UUID, page: int, size: int) -> RepDealsOut:
    """한 담당자의 영업 건과 단계별 진입일 한 페이지"""
    user = await auth_repository.get_user(session, user_id)
    facts = await repository.list_owner_deal_facts(session, user.id, (page - 1) * size, size)
    total_items = await repository.count_owner_deals(session, user.id)
    stage_dates: dict[UUID, dict[str, date]] = defaultdict(dict)
    for deal_id, stage, entered_at in await repository.list_stage_entries(session, [fact[0].id for fact in facts]):
        stage_dates[deal_id].setdefault(stage.value, clock.kst_date(entered_at))
    return RepDealsOut.of(
        user,
        [
            RepDealOut.of(
                deal,
                signal,
                analysis,
                notice_date,
                result,
                stage_dates[deal.id],
                (notice_date - clock.kst_date(deal.created_at)).days if notice_date else None,
            )
            for deal, _, signal, analysis, notice_date, result in facts
        ],
        page,
        size,
        total_items,
    )


async def get_impact(session: AsyncSession, first_day: date | None, last_day: date | None) -> ImpactOut:
    """공고보다 앞선 정도, 절약 시간 추정, 기록된 계약 금액"""
    first, last = resolve_period(first_day, last_day)
    facts = await repository.list_deal_facts(session)
    lead_days = _lead_days([fact for fact in facts if first <= clock.kst_date(fact[0].created_at) <= last])
    before_notice = sum(days > 0 for days in lead_days)
    lowered_count = (await repository.sum_signal_stats(session, first, last))[3]
    minutes_per_article = get_settings().minutes_per_article
    won_count, amount = (await repository.sum_user_stats(session, first, last))[2:]

    by_facility: dict[str | None, list[int]] = defaultdict(list)
    by_month: dict[str, list[int]] = defaultdict(list)
    for _, _, _, analysis, _, result in facts:
        if result is None or not result.inbody_won or not first <= clock.kst_date(result.created_at) <= last:
            continue
        by_facility[analysis.facility_type if analysis else None].append(result.contract_amount_krw or 0)
        by_month[clock.kst_date(result.created_at).strftime("%Y-%m")].append(result.contract_amount_krw or 0)
    return ImpactOut.of(
        first,
        last,
        await repository.get_stats_updated_at(session),
        LeadTimeOut.of(
            _median(lead_days),
            RatioOut.of(
                round(before_notice / len(lead_days), 3) if lead_days else None,
                before_notice,
                len(lead_days),
            ),
        ),
        ScreeningOut.of(
            lowered_count,
            lowered_count * minutes_per_article,
            "loweredCount × minutesPerArticle",
            minutes_per_article,
        ),
        RevenueOut.of(
            won_count,
            amount,
            [
                FacilityRevenueOut.of(facility_type, len(amounts), sum(amounts))
                for facility_type, amounts in sorted(by_facility.items(), key=lambda item: item[0] or "")
            ],
            [MonthRevenueOut.of(month, len(amounts), sum(amounts)) for month, amounts in sorted(by_month.items())],
        ),
    )


_INGEST_WINDOW_HOURS = 24
_INGEST_FAILURE_LIMIT = 20
_INGEST_RECENT_LIMIT = 2
_SIMILARITY_RUN_LIMIT = 10


def _resolve_year_period(first_day: date | None, last_day: date | None) -> tuple[date, date]:
    """빈 쪽을 최근 1년으로 채우고 순서 확인"""
    last = last_day or clock.today_kst()
    return resolve_period(first_day or feed_utils.add_months(last, -12) + timedelta(days=1), last)


async def _eval_facts(session: AsyncSession, first: date, last: date) -> list[EvalFact]:
    """기간에 결과가 확정된 평가 행의 판정 품질용 값"""
    return [
        EvalFact(
            case_id=row.id,
            title=row.article_title,
            published_at=row.published_at,
            label=row.label,
            neg_reason=row.neg_reason,
            predicted_tier=row.predicted_tier,
            predicted_lowered_reason=row.predicted_lowered_reason,
            procurement_status=row.procurement_status,
        )
        for row in await repository.list_evals_confirmed(session, first, last)
    ]


def _ratio_out(count: int, total: int) -> RatioOut:
    """분자와 분모와 그 비율"""
    return RatioOut.of(utils.ratio(count, total), count, total)


async def get_evaluation(session: AsyncSession, first_day: date | None, last_day: date | None) -> EvaluationOut:
    """규칙 판정의 품질, 유사도 평가 기록, 평가 데이터 현황"""
    first, last = _resolve_year_period(first_day, last_day)
    rows = await repository.list_evals_confirmed(session, first, last)
    facts = await _eval_facts(session, first, last)
    lowered = [fact for fact in facts if fact.is_lowered]
    positives = [fact for fact in facts if fact.label == EvalLabel.POSITIVE]
    post_openings = [fact for fact in facts if fact.is_post_opening]
    found = (ProcurementStatus.ALREADY_ORDERED, ProcurementStatus.NOTICE_POSTED)
    restore_times = await repository.list_restore_times(
        session, clock.kst_day_start(first), clock.kst_day_start(last + timedelta(days=1))
    )
    cluster_edits = await repository.count_cluster_edits(
        session, clock.kst_day_start(first), clock.kst_day_start(last + timedelta(days=1))
    )
    labels = Counter(row.label for row in rows)
    reasons = Counter(row.neg_reason for row in rows)
    topic_labels = Counter((row.topic_type, row.label) for row in rows)
    return EvaluationOut.of(
        first,
        last,
        len(facts),
        len(facts) < utils.LOW_SAMPLE_SIZE,
        RuleFilterOut.of(
            _ratio_out(sum(fact.should_be_lowered for fact in lowered), len(lowered)),
            MissedPreArticlesOut.of(
                sum(fact.is_lowered for fact in positives),
                [fact.case_id for fact in positives if fact.is_lowered],
            ),
            ProcurementMatchOut.of(
                _ratio_out(sum(fact.procurement_status in found for fact in positives), len(positives)),
                _ratio_out(
                    sum(fact.procurement_status == ProcurementStatus.ALREADY_ORDERED for fact in post_openings),
                    len(post_openings),
                ),
            ),
            len(restore_times),
            [TopicLabelCountsOut.of(topic_type, topic_labels) for topic_type in TopicType],
        ),
        SimilarityOut.of(
            None,
            [
                SimilarityRunOut.of(run, clock.kst_date(run.evaluated_at))
                for run in await repository.list_recent_sim_evals(session, _SIMILARITY_RUN_LIMIT)
            ],
        ),
        ClusteringOut.of(cluster_edits),
        DatasetOut.of(len(rows), labels, reasons, sum(row.label_source == LabelSource.DEAL_RESULT for row in rows)),
    )


async def list_rule_errors(
    session: AsyncSession, first_day: date | None, last_day: date | None, page: int, size: int
) -> RuleErrorsOut:
    """기간에 결과가 확정된 기사 중 규칙이 틀린 것 한 페이지"""
    first, last = _resolve_year_period(first_day, last_day)
    facts = await _eval_facts(session, first, last)
    errors = utils.find_rule_errors(facts)
    return RuleErrorsOut.of(
        first,
        last,
        len(facts),
        len(facts) < utils.LOW_SAMPLE_SIZE,
        [RuleErrorOut.of(error) for error in errors[(page - 1) * size : page * size]],
        page,
        size,
        len(errors),
    )


async def get_ingest(session: AsyncSession) -> IngestOut:
    """실패 기사와 최근 적재량, 걸린 시간"""
    count, average = await repository.get_ingest_stats(session, clock.now_utc() - timedelta(hours=_INGEST_WINDOW_HOURS))
    return IngestOut.of(
        _INGEST_WINDOW_HOURS,
        count,
        round(count / (_INGEST_WINDOW_HOURS * 2), 2),
        round(average) if average is not None else None,
        [
            IngestFailureOut.of(signal, ingest)
            for signal, ingest in await repository.list_failed_ingests(session, _INGEST_FAILURE_LIMIT)
        ],
        [
            IngestRecentOut.of(signal, ingest)
            for signal, ingest in await repository.list_recent_ingests(session, _INGEST_RECENT_LIMIT)
        ],
    )
