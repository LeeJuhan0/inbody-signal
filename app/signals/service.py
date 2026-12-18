import asyncio
from collections import Counter
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository as auth_repository
from app.bids import repository as bids_repository
from app.bids.enums import ProcurementStatus
from app.bids.models import BidNotice
from app.clients import article as article_client
from app.clients import bedrock, naver
from app.core import clock, ids
from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, RateLimitedError
from app.core.schemas import ListData, PageOut, UserRefOut
from app.organizations import repository as organizations_repository
from app.organizations import utils as organizations_utils
from app.organizations.enums import DepartmentSource
from app.organizations.models import OrganizationDepartment
from app.signals import repository, utils
from app.signals.enums import AnalysisStatus, CaseOutcome, ClusterAction, LoweredReason, Tier, WatchPointType
from app.signals.exceptions import (
    ArticleFetchFailedError,
    OrganizationNotIdentifiedError,
    SignalAlreadyClusteredError,
    SignalAlreadyInTierError,
    SignalDuplicateError,
    SignalNotClusteredError,
    SignalNotRestorableError,
)
from app.signals.models import Comment, Signal, SignalEval, SignalMark, TierJudgment
from app.signals.schemas import (
    AnalysisErrorOut,
    AnalysisOut,
    SignalSubmitRequest,
    CaseOut,
    CaseResultOut,
    HighlightOut,
    SignalDetailOut,
    SimilarCaseOut,
    WatchPointOut,
    ChunksOut,
    ClusterOut,
    ClusterRequest,
    CommentOut,
    CommentRequest,
    DepartmentOut,
    DepartmentRequest,
    DepartmentUpdateOut,
    DuplicateOut,
    FeedData,
    MarksOut,
    PriceRangeOut,
    ProcurementOut,
    RestoreOut,
    SignalCardOut,
    TierCountsOut,
)

_SIMILAR_CASE_COUNT = 3
_EVALUATION_RUN_COUNT = 200
_MIN_EVALUATION_CASES = 10
_COMMENTS_PER_MINUTE = 20
_SUBMISSIONS_PER_MINUTE = 5


async def list_feed(session: AsyncSession, user_id: UUID, tier: Tier, facility_type: str | None, page: int, size: int) -> FeedData:
    """탭별 건수와 요청한 탭의 카드 한 페이지"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signals = await repository.list_analyzed_signals(session, facility_type)
    judged = [(signal, signal.judge_feed_tier(today, now_window_months)) for signal in signals]
    clusters: dict[UUID, list[tuple[Signal, TierJudgment]]] = {}
    for pair in judged:
        clusters.setdefault(pair[0].cluster_id, []).append(pair)
    judged = [min(members, key=_representative_key) for members in clusters.values()]
    counts = Counter(judgment.tier for _, judgment in judged)
    in_tab = sorted(
        (pair for pair in judged if pair[1].tier == tier),
        key=_feed_sort_key,
    )
    on_page = in_tab[(page - 1) * size : page * size]

    items = await _cards(session, user_id, on_page, today)
    return FeedData(
        counts=TierCountsOut(now=counts[Tier.NOW], watch=counts[Tier.WATCH], lowered=counts[Tier.LOWERED]),
        items=items,
        page=PageOut(
            page=page, size=size, total_items=len(in_tab), total_pages=utils.total_pages(len(in_tab), size)
        ),
    )


async def _cards(
    session: AsyncSession, user_id: UUID, on_page: list[tuple[Signal, TierJudgment]], today: date
) -> list[SignalCardOut]:
    """판정된 기사들의 카드, 딸린 값은 묶어서 조회"""
    signal_ids = [signal.id for signal, _ in on_page]
    comment_counts = await repository.count_comments(session, signal_ids)
    marks = {mark.signal_id: mark for mark in await repository.list_marks(session, user_id, signal_ids)}
    chunk_texts = {(chunk.signal_id, chunk.slot): chunk.text for chunk in await repository.list_chunks(session, signal_ids)}
    analyses = [signal.analysis for signal, _ in on_page if signal.analysis]
    organization_ids = [analysis.organization_id for analysis in analyses if analysis.organization_id]
    departments = await organizations_repository.list_departments(session, organization_ids)
    facility_types = [analysis.facility_type for analysis in analyses if analysis.facility_type]
    price_ranges = await repository.list_price_ranges(session, facility_types)
    notice_nos = [
        signal.procurement.first_bid_notice_no
        for signal, _ in on_page
        if signal.procurement and signal.procurement.first_bid_notice_no
    ] + [department.source_bid_notice_no for department in departments if department.source_bid_notice_no]
    notices = {notice.bid_notice_no: notice for notice in await bids_repository.list_notices(session, notice_nos)}
    members = await repository.list_cluster_members(session, [signal.cluster_id for signal, _ in on_page])

    return [
        SignalCardOut(
            id=signal.id,
            title=signal.title,
            publisher=signal.publisher,
            published_at=signal.published_at,
            org_name=signal.analysis.org_name if signal.analysis else None,
            facility_type=signal.analysis.facility_type if signal.analysis else None,
            topic_type=signal.analysis.topic_type if signal.analysis else None,
            tier=judgment.tier,
            tier_reason=judgment.reason,
            lowered_reason=judgment.lowered_reason,
            expected_open_date=_open_date(signal),
            expected_open_text=signal.analysis.expected_open_text if signal.analysis else None,
            budget_stage=signal.analysis.budget_stage if signal.analysis else None,
            budget_amount_krw=signal.analysis.budget_amount_krw if signal.analysis else None,
            days_until_open=_days_until(_open_date(signal), today),
            chunks=_chunks_out(signal.id, chunk_texts),
            procurement=_procurement_out(signal, notices),
            department=_department_out(signal, departments, notices),
            price_range=_price_range_out(signal, price_ranges),
            owner=UserRefOut(user_id=signal.deal.owner_id, name=signal.deal.owner.name) if signal.deal else None,
            comment_count=comment_counts.get(signal.id, 0),
            my_marks=_marks_out(marks.get(signal.id)),
            article_url=signal.article_url,
            duplicates=_duplicates_out(signal, members),
            overridden=signal.override is not None,
        )
        for signal, judgment in on_page
    ]


_EMPTY_CHUNK_NAMES = {
    "budget_amount": ("budgetAmount", "사업비가"),
    "budget_stage": ("budgetStage", "예산 단계가"),
    "need": ("need", "도입 필요성이"),
    "timeline": ("timeline", "일정이"),
}


async def get_signal_detail(session: AsyncSession, user_id: UUID, signal_id: UUID) -> SignalDetailOut:
    """펼친 카드 한 장, 근거와 유심히 볼 부분과 참고 사례"""
    today = clock.today_kst()
    signal = await repository.get_analyzed_signal(session, signal_id)
    judgment = signal.judge_feed_tier(today, get_settings().now_window_months)
    card = (await _cards(session, user_id, [(signal, judgment)], today))[0]
    cases = await repository.list_similar_cases(session, signal.id)
    return SignalDetailOut(
        **dict(card),
        evidence_sentence=signal.analysis.evidence_sentence if signal.analysis else None,
        keywords=(signal.analysis.keywords if signal.analysis else None) or [],
        watch_points=_watch_points(card, judgment, [signal_eval for signal_eval, _ in cases]),
        similar_cases=[
            SimilarCaseOut(
                case_id=signal_eval.id,
                title=signal_eval.article_title,
                org_name=signal_eval.org_name,
                published_at=signal_eval.published_at,
                outcome=utils.case_outcome(signal_eval.label, signal_eval.neg_reason),
                notice_date=signal_eval.notice_date,
                lead_days=utils.lead_days(signal_eval.published_at, signal_eval.notice_date),
                budget_krw=notice.budget_krw if notice else None,
            )
            for signal_eval, notice in cases
        ],
    )


def _watch_points(card: SignalCardOut, judgment: TierJudgment, cases: list[SignalEval]) -> list[WatchPointOut]:
    """빈 칸, 음성 이웃, 무관 판정 순 알릴 점"""
    points = [
        WatchPointOut(type=WatchPointType.EMPTY_CHUNK, slot=slot, message=f"{subject} 기사에 없습니다. 기관에 확인하세요.")
        for field, (slot, subject) in _EMPTY_CHUNK_NAMES.items()
        if getattr(card.chunks, field) is None
    ]
    nearest_outcome = utils.case_outcome(cases[0].label, cases[0].neg_reason) if cases else None

    if nearest_outcome in (CaseOutcome.POST_OPENING, CaseOutcome.NO_NOTICE, CaseOutcome.ITEM_MISMATCH):
        message = f"가장 비슷한 사례 \"{cases[0].article_title}\"의 결과는 {utils.OUTCOME_LABELS[nearest_outcome]}입니다."
        points.append(WatchPointOut(type=WatchPointType.NEGATIVE_NEIGHBOR, slot=None, message=message))

    if judgment.lowered_reason == LoweredReason.IRRELEVANT:
        points.append(WatchPointOut(type=WatchPointType.IRRELEVANT, slot=None, message="주제 유형이 기타입니다."))
    return points


async def get_case(session: AsyncSession, case_id: UUID) -> CaseOut:
    """참고 사례의 저장된 본문과 결과"""
    signal_eval, signal, notice = await repository.get_case(session, case_id)
    body = signal_eval.body or (signal.body if signal else None)
    slot_texts = {chunk.slot: chunk.text for chunk in await repository.list_eval_chunks(session, signal_eval.id)}
    days = utils.lead_days(signal_eval.published_at, signal_eval.notice_date)
    result = None

    if signal_eval.bid_notice_no is not None:
        result = CaseResultOut(
            notice_no=signal_eval.bid_notice_no,
            notice_title=notice.title if notice else None,
            notice_date=signal_eval.notice_date,
            budget_krw=notice.budget_krw if notice else None,
            winner_type=utils.winner_type(signal_eval.win_result),
        )
    return CaseOut(
        case_id=signal_eval.id,
        title=signal_eval.article_title,
        publisher=signal_eval.publisher or (signal.publisher if signal else None),
        published_at=signal_eval.published_at,
        org_name=signal_eval.org_name,
        facility_type=signal_eval.facility_type,
        outcome=utils.case_outcome(signal_eval.label, signal_eval.neg_reason),
        article_url=signal_eval.article_url,
        body=body,
        highlights=[
            HighlightOut(slot=_EMPTY_CHUNK_NAMES[slot][0], start=start, end=end)
            for slot, start, end in utils.find_highlights(body, slot_texts)
            if slot in _EMPTY_CHUNK_NAMES
        ],
        result=result,
        notes=[f"기사에서 공고까지 {days}일 걸렸다."] if days is not None else [],
    )



async def list_comments(session: AsyncSession, user_id: UUID, signal_id: UUID, page: int, size: int) -> ListData[CommentOut]:
    """기사의 댓글 한 페이지"""
    signal = await repository.get_signal(session, signal_id)
    comments = await repository.list_comments(session, signal.id, (page - 1) * size, size)
    total_items = (await repository.count_comments(session, [signal.id])).get(signal.id, 0)
    return ListData(
        items=[_comment_out(comment, comment.author.name, user_id) for comment in comments],
        page=PageOut(page=page, size=size, total_items=total_items, total_pages=utils.total_pages(total_items, size)),
    )


async def create_comment(session: AsyncSession, user_id: UUID, signal_id: UUID, request: CommentRequest) -> CommentOut:
    """로그인 사용자의 댓글 등록"""
    signal = await repository.get_signal(session, signal_id)

    if await repository.count_comments_since(session, user_id, _a_minute_ago()) >= _COMMENTS_PER_MINUTE:
        raise RateLimitedError()

    author = await auth_repository.get_user(session, user_id)
    comment = await repository.save_comment(session, signal.id, author.id, request.content)
    return _comment_out(comment, author.name, user_id)


async def delete_comment(session: AsyncSession, user_id: UUID, comment_id: UUID) -> None:
    """본인 댓글 삭제"""
    comment = await repository.get_comment(session, comment_id)

    if comment.author_id != user_id:
        raise ForbiddenError()

    await repository.delete_comment(session, comment)
    return None



async def restore_signal(session: AsyncSession, user_id: UUID, signal_id: UUID) -> RestoreOut:
    """무관이나 담당자가 정한 단계를 되돌려 다시 판정"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signal = await repository.get_signal_for_update(session, signal_id)

    if signal.override is None and signal.judge_tier(today, now_window_months).lowered_reason != LoweredReason.IRRELEVANT:
        raise SignalNotRestorableError()

    if signal.override is not None:
        await repository.delete_override(session, signal)
    else:
        await repository.save_restore(session, signal, user_id)
    judgment = signal.judge_feed_tier(today, now_window_months)
    return RestoreOut(
        signal_id=signal.id, tier=judgment.tier, tier_reason=judgment.reason, lowered_reason=judgment.lowered_reason
    )



async def hold_signal(session: AsyncSession, user_id: UUID, signal_id: UUID) -> RestoreOut:
    """지금 연락이나 지켜보기의 기사를 담당자가 보류로"""
    return await _override_tier(session, user_id, signal_id, Tier.LOWERED)


async def promote_signal(session: AsyncSession, user_id: UUID, signal_id: UUID) -> RestoreOut:
    """지켜보기나 보류의 기사를 담당자가 지금 연락으로"""
    return await _override_tier(session, user_id, signal_id, Tier.NOW)


async def _override_tier(session: AsyncSession, user_id: UUID, signal_id: UUID, tier: Tier) -> RestoreOut:
    """기사의 단계를 담당자가 직접 정함"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signal = await repository.get_signal_for_update(session, signal_id)

    if signal.judge_feed_tier(today, now_window_months).tier == tier:
        raise SignalAlreadyInTierError()

    await repository.save_override(session, signal, await auth_repository.get_user(session, user_id), tier)
    judgment = signal.judge_feed_tier(today, now_window_months)
    return RestoreOut(
        signal_id=signal.id, tier=judgment.tier, tier_reason=judgment.reason, lowered_reason=judgment.lowered_reason
    )


async def update_department(
    session: AsyncSession, user_id: UUID, signal_id: UUID, request: DepartmentRequest
) -> DepartmentUpdateOut:
    """담당자가 확인한 부서를 기관과 시설 유형에 저장"""
    signal = await repository.get_signal_for_update(session, signal_id)

    if signal.analysis is None or signal.analysis.organization_id is None:
        raise OrganizationNotIdentifiedError()

    facility_type = signal.analysis.facility_type or organizations_utils.COMMON_FACILITY_TYPE
    department = await organizations_repository.save_user_department(
        session, signal.analysis.organization_id, facility_type, request.name, request.phone, user_id
    )
    return DepartmentUpdateOut(signal_id=signal.id, department=_department_out(signal, [department], {}))


async def merge_cluster(session: AsyncSession, user_id: UUID, signal_id: UUID, request: ClusterRequest) -> ClusterOut:
    """기사의 묶음을 상대 기사의 묶음에 합침"""
    locked = {
        locked_id: await repository.lock_signal(session, locked_id)
        for locked_id in sorted({signal_id, request.target_signal_id})
    }
    signal, target = locked[signal_id], locked[request.target_signal_id]

    if signal.cluster_id == target.cluster_id:
        raise SignalAlreadyClusteredError()

    await repository.move_cluster(session, signal.cluster_id, target.cluster_id)
    await repository.save_cluster_edit(session, signal.id, user_id, ClusterAction.MERGE)
    members = await repository.list_cluster_members(session, [target.cluster_id])
    return ClusterOut(signal_id=signal.id, duplicates=[_duplicate_out(member) for member in members if member.id != signal.id])


async def split_cluster(session: AsyncSession, user_id: UUID, signal_id: UUID) -> ClusterOut:
    """기사 한 건을 묶음에서 빼 혼자인 묶음으로"""
    signal = await repository.lock_signal(session, signal_id)

    if len(await repository.list_cluster_members(session, [signal.cluster_id])) < 2:
        raise SignalNotClusteredError()

    signal.cluster_id = ids.new_id()
    await repository.save_cluster_edit(session, signal.id, user_id, ClusterAction.SPLIT)
    return ClusterOut(signal_id=signal.id, duplicates=[])


def _representative_key(pair: tuple[Signal, TierJudgment]) -> Any:
    """묶음 안에서 카드로 보일 기사를 고르는 순서"""
    return utils.representative_key(pair[0].override is not None, pair[0].deal is not None, pair[1].tier, _feed_sort_key(pair))


def _feed_sort_key(pair: tuple[Signal, TierJudgment]) -> Any:
    """탭 안에서 카드를 늘어놓는 순서"""
    return utils.feed_sort_key(_open_date(pair[0]), pair[0].published_at, pair[0].id)


def _duplicates_out(signal: Signal, members: list[Signal]) -> list[DuplicateOut]:
    """같은 묶음의 다른 기사들"""
    return [
        _duplicate_out(member) for member in members if member.cluster_id == signal.cluster_id and member.id != signal.id
    ]


def _duplicate_out(signal: Signal) -> DuplicateOut:
    """묶음에 든 기사 한 건의 요약"""
    return DuplicateOut(
        signal_id=signal.id, title=signal.title, publisher=signal.publisher, published_at=signal.published_at
    )


def _comment_out(comment: Comment, author_name: str, user_id: UUID) -> CommentOut:
    """댓글 응답과 내 것 여부"""
    return CommentOut(
        comment_id=comment.id,
        author=UserRefOut(user_id=comment.author_id, name=author_name),
        content=comment.content,
        created_at=comment.created_at,
        mine=comment.author_id == user_id,
    )


def _open_date(signal: Signal) -> date | None:
    """분석이 읽은 예상 개소일"""
    return signal.analysis.expected_open_date if signal.analysis else None


def _days_until(open_date: date | None, today: date) -> int | None:
    """오늘부터 예상 개소일까지 남은 날"""
    return (open_date - today).days if open_date else None


def _chunks_out(signal_id: UUID, chunk_texts: dict[tuple[UUID | None, str], str]) -> ChunksOut:
    """기사 한 건의 칸별 청크 문장"""
    return ChunksOut(
        budget_amount=chunk_texts.get((signal_id, "budget_amount")),
        budget_stage=chunk_texts.get((signal_id, "budget_stage")),
        need=chunk_texts.get((signal_id, "need")),
        timeline=chunk_texts.get((signal_id, "timeline")),
        summary=chunk_texts.get((signal_id, "summary")),
    )


def _procurement_out(signal: Signal, notices: dict[str, BidNotice]) -> ProcurementOut:
    """조달 대조 요약, 없으면 미확인"""
    procurement = signal.procurement

    if procurement is None:
        return ProcurementOut(
            status=ProcurementStatus.NOT_FOUND,
            first_notice_date=None,
            notice_title=None,
            notice_url=None,
            org_notice_count=0,
        )

    notice = notices.get(procurement.first_bid_notice_no or "")
    return ProcurementOut(
        status=procurement.status,
        first_notice_date=procurement.first_notice_date,
        notice_title=notice.title if notice else None,
        notice_url=notice.notice_url if notice else None,
        org_notice_count=procurement.org_notice_count,
    )


def _marks_out(mark: SignalMark | None) -> MarksOut:
    """내 표시, 없으면 둘 다 꺼짐"""
    return MarksOut(liked=mark.liked if mark else False, saved=mark.saved if mark else False)


def _department_out(
    signal: Signal, departments: list[OrganizationDepartment], notices: dict[str, BidNotice]
) -> DepartmentOut:
    """담당자 입력, 기사 문장, 과거 공고 순 부서"""
    analysis = signal.analysis
    organization_id = analysis.organization_id if analysis else None
    facility_type = analysis.facility_type if analysis else None
    typed = organizations_utils.pick_department(departments, organization_id, facility_type, DepartmentSource.USER_INPUT)

    if typed is not None:
        return DepartmentOut(
            name=typed.dept_name, source="userInput", evidence=None, phone=typed.dept_phone, source_url=None
        )

    if analysis is not None and analysis.dept_name:
        return DepartmentOut(
            name=analysis.dept_name, source="article", evidence=analysis.dept_evidence, phone=None, source_url=None
        )

    past = organizations_utils.pick_department(departments, organization_id, facility_type, DepartmentSource.PAST_NOTICE)

    if past is not None:
        notice = notices.get(past.source_bid_notice_no or "")
        return DepartmentOut(
            name=past.dept_name,
            source="pastNotice",
            evidence=notice.title if notice else None,
            phone=past.dept_phone,
            source_url=notice.notice_url if notice else None,
        )

    return DepartmentOut(name=None, source="unknown", evidence=None, phone=None, source_url=None)


def _price_range_out(signal: Signal, price_ranges: dict[str, tuple[int, int, int]]) -> PriceRangeOut | None:
    """기사의 시설 유형에 해당하는 금액 범위"""
    facility_type = signal.analysis.facility_type if signal.analysis else None

    if facility_type not in price_ranges:
        return None

    low, high, count = price_ranges[facility_type]
    return PriceRangeOut(min_krw=low, max_krw=high, case_count=count)


async def import_research_evals(
    session: AsyncSession,
    rows: list[Mapping[str, Any]],
    chunks: Mapping[int, list[tuple[str, str]]],
    embeddings: Mapping[str, list[float]],
) -> int:
    """연구용 평가 데이터에서 아직 없는 행만 가져오기"""
    known_urls = await repository.list_eval_urls(session)
    new_rows = [row for row in rows if row["article_url"] not in known_urls]
    for row in new_rows:
        row_chunks = [(slot, text, embeddings.get(text)) for slot, text in chunks.get(row["id"], [])]
        await repository.save_imported_eval(session, utils.research_eval_values(row), row_chunks)
    return len(new_rows)


async def submit_signal(session: AsyncSession, user_id: UUID | None, request: SignalSubmitRequest) -> tuple[UUID, bool]:
    """기사 접수, 기사 id 와 발행일을 아는지 여부"""
    values = await _article_values(request)
    known = await repository.get_signal_by_url(session, request.url)

    if known is not None and not _is_reanalyzable(known):
        raise SignalDuplicateError(known.id)

    published_at = values["published_at"]
    values["published_at"] = published_at or clock.today_kst()

    if user_id and await repository.count_submissions_since(session, user_id, _a_minute_ago()) >= _SUBMISSIONS_PER_MINUTE:
        raise RateLimitedError()

    if known is None:
        signal_id = await repository.insert_signal(session, values | {"article_url": request.url, "submitted_by_id": user_id})

        if signal_id is None:
            signal = await repository.get_signal_by_url(session, request.url)
            raise SignalDuplicateError(signal.id) if signal else ArticleFetchFailedError()

        return signal_id, published_at is not None

    signal = await repository.lock_signal(session, known.id)

    if not _is_reanalyzable(signal):
        raise SignalDuplicateError(signal.id)

    for name, value in values.items():
        setattr(signal, name, value)
    signal.analysis_status = AnalysisStatus.ANALYZING
    signal.updated_at = clock.now_utc()
    return signal.id, published_at is not None


async def search_news(limit: int, since: datetime | None = None) -> list[str]:
    """제목에 시설 유형과 단계 낱말이 있는 최신 기사 주소"""
    urls: dict[str, None] = {}
    for keyword in utils.NEWS_KEYWORDS:
        for url, title in await naver.search_news(keyword, limit, since):
            if utils.is_article_url(url) and utils.is_keyword_in_title(keyword, title) and utils.is_stage_in_title(title):
                urls.setdefault(url)
    return list(urls)


async def list_new_urls(session: AsyncSession, urls: list[str]) -> list[str]:
    """아직 저장하지 않은 기사 주소만"""
    known = await repository.list_known_urls(session, urls)
    return [url for url in urls if url not in known]


async def collect_article(session: AsyncSession, url: str) -> tuple[UUID, bool] | None:
    """수집한 기사 접수, 중복이거나 수집 실패면 None"""
    try:
        return await submit_signal(session, None, SignalSubmitRequest(url=url))
    except (SignalDuplicateError, ArticleFetchFailedError):
        return None


async def get_analysis(session: AsyncSession, user_id: UUID, signal_id: UUID) -> AnalysisOut:
    """기사 넣기의 진행 상태, 끝났으면 카드 포함"""
    signal = await repository.get_signal(session, signal_id)
    status = AnalysisStatus.FAILED if _is_reanalyzable(signal) else signal.analysis_status
    return AnalysisOut(
        signal_id=signal.id,
        status=status,
        signal=await get_signal_detail(session, user_id, signal.id) if status == AnalysisStatus.DONE else None,
        error=AnalysisErrorOut() if status == AnalysisStatus.FAILED else None,
    )


async def read_submitted(session: AsyncSession, signal_id: UUID) -> tuple[str, str, str, date]:
    """분석할 기사의 제목 본문 주소 발행일"""
    signal = await repository.get_signal(session, signal_id)
    return signal.title, signal.body or "", signal.article_url, signal.published_at


async def extract(title: str, body: str, published_at: date | None) -> tuple[dict[str, Any], dict[str, str], list[list[float]], date | None]:
    """분석 값, 칸별 청크, 임베딩, 본문에 적힌 발행일 추출"""
    text = utils.extraction_input(title, body, published_at)
    raw = await bedrock.extract_json(utils.EXTRACTION_SYSTEM, text, utils.EXTRACTION_SCHEMA)
    values, chunks, extracted_date = await asyncio.to_thread(utils.clean_extraction, raw, body)

    if "summary" not in chunks:
        raise ValueError("요약이 없는 추출 결과")

    return values, chunks, await bedrock.embed(list(chunks.values())), extracted_date


async def save_analysis(
    session: AsyncSession,
    signal_id: UUID,
    values: dict[str, Any],
    chunks: dict[str, str],
    vectors: list[list[float]],
    published_at: date | None,
) -> None:
    """분석 값, 청크, 참고 사례를 저장하고 분석 완료 처리"""
    signal = await repository.lock_signal(session, signal_id)

    if published_at is not None and published_at <= clock.today_kst():
        signal.published_at = published_at
    org_name = values["org_name"]
    organization_id = await organizations_repository.get_or_create_organization(session, org_name) if org_name else None
    rows = [(slot, chunk, vector) for (slot, chunk), vector in zip(chunks.items(), vectors, strict=True)]
    await repository.save_analysis(session, signal_id, values | {"organization_id": organization_id}, rows)
    candidates = await repository.list_eval_embeddings(session, signal.article_url)
    query = dict(zip(chunks, vectors, strict=True))
    case_ids = await asyncio.to_thread(utils.rank_similar_cases, query, candidates, _SIMILAR_CASE_COUNT)
    await repository.replace_similar_cases(session, signal_id, case_ids)
    window = timedelta(days=utils.DUPLICATE_WINDOW_DAYS)
    nearby = await repository.list_duplicate_candidates(
        session, signal_id, signal.published_at - window, signal.published_at + window
    )
    duplicate_id = await asyncio.to_thread(utils.nearest_duplicate, vectors, nearby)

    if duplicate_id is not None:
        signal.cluster_id = (await repository.get_signal(session, duplicate_id)).cluster_id
        await repository.save_cluster_edit(session, signal_id, None, ClusterAction.AUTO)
    signal.analysis_status = AnalysisStatus.DONE


async def fail_analysis(session: AsyncSession, signal_id: UUID) -> None:
    """기사의 분석 상태를 실패로 기록"""
    (await repository.lock_signal(session, signal_id)).analysis_status = AnalysisStatus.FAILED


async def _article_values(request: SignalSubmitRequest) -> dict[str, Any]:
    """직접 입력이 없으면 주소에서 수집한 기사 값"""
    if request.title is not None and request.body is not None:
        return {"title": request.title, "body": request.body, "publisher": None, "published_at": None}

    try:
        fetched = await article_client.fetch(request.url)
    except article_client.ArticleFetchError as error:
        raise ArticleFetchFailedError() from error
    return {
        "title": fetched.title,
        "body": fetched.body,
        "publisher": fetched.publisher,
        "published_at": fetched.published_at,
    }


def _is_reanalyzable(signal: Signal) -> bool:
    """실패했거나 분석이 멈춰 다시 받을 수 있는 기사인지"""
    return utils.is_reanalyzable(signal.analysis_status, signal.updated_at, clock.now_utc())


def _a_minute_ago() -> datetime:
    """분당 상한을 셀 기준 시각"""
    return clock.now_utc() - timedelta(minutes=1)


async def run_similarity_evaluation(session: AsyncSession) -> dict[str, float | int] | None:
    """평가 데이터 전체로 참고 사례 검색 평가를 돌려 저장"""
    labels = dict(await repository.list_eval_labels(session))
    scores: dict[tuple[UUID, UUID], float] = {}
    for case_id, other_id, similarity in await repository.list_eval_slot_similarities(session):
        scores[case_id, other_id] = scores.get((case_id, other_id), 0.0) + utils.SIMILAR_CASE_WEIGHT * similarity
    with_chunks = {case_id for case_id, _ in scores}
    labels = {case_id: label for case_id, label in labels.items() if case_id in with_chunks}

    if len(labels) < _MIN_EVALUATION_CASES:
        return None

    result = await asyncio.to_thread(utils.evaluate_similarity, labels, scores, _EVALUATION_RUN_COUNT)
    await repository.save_sim_eval(
        session, result | {"evaluated_at": clock.now_utc(), "embedding_model": bedrock.EMBEDDING_MODEL}
    )
    return result
