import asyncio
from collections import Counter
from functools import partial
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.bids import service as bids_service
from app.cases import repository as cases_repository
from app.cases import service as cases_service
from app.clients import article as article_client
from app.clients import bedrock, naver
from app.core import clock, ids
from app.core.config import get_settings
from app.core.exceptions import RateLimitedError
from app.core.schemas import PageOut, total_pages
from app.organizations import utils as organizations_utils
from app.organizations import service as organizations_service
from app.feed import repository, utils
from app.feed.enums import AnalysisStatus, ClusterAction, LoweredReason, Tier
from app.feed.exceptions import (
    AnalysisMismatchError,
    ArticleFetchFailedError,
    OrganizationNotIdentifiedError,
    SignalAlreadyClusteredError,
    SignalAlreadyInTierError,
    SignalDuplicateError,
    SignalNotClusteredError,
    SignalNotRestorableError,
)
from app.feed.models import Signal, SignalMark, TierJudgment
from app.feed.schemas import (
    CollectedAnalysisRequest,
    CollectedOut,
    ArticleDepartmentOut,
    AnalysisErrorOut,
    AnalysisOut,
    SignalSubmitRequest,
    SignalDetailOut,
    ClusterOut,
    ClusterRequest,
    DepartmentRequest,
    DepartmentUpdateOut,
    DuplicateOut,
    FeedData,
    MarksOut,
    RestoreOut,
    SignalCardOut,
    TierCountsOut,
)

_SIMILAR_CASE_COUNT = 3
_SUBMISSIONS_PER_MINUTE = 5


async def list_feed(session: AsyncSession, user_id: UUID, tier: Tier, facility_type: str | None, page: int, size: int) -> FeedData:
    """탭별 건수와 요청한 탭의 카드 한 페이지"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signals = await repository.list_analyzed_signals(session, facility_type)
    facts = await repository.list_tier_facts(session, [signal.id for signal in signals])
    owned_ids = {signal_id for signal_id, fact in facts.items() if fact.owner_name is not None}
    judged = [(signal, signal.judge_feed_tier(today, now_window_months, facts[signal.id])) for signal in signals]
    clusters: dict[UUID, list[tuple[Signal, TierJudgment]]] = {}
    for pair in judged:
        clusters.setdefault(pair[0].cluster_id, []).append(pair)
    judged = [min(members, key=partial(_representative_key, owned_ids)) for members in clusters.values()]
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
            page=page, size=size, total_items=len(in_tab), total_pages=total_pages(len(in_tab), size)
        ),
    )


async def _cards(
    session: AsyncSession, user_id: UUID, on_page: list[tuple[Signal, TierJudgment]], today: date
) -> list[SignalCardOut]:
    """판정된 기사들의 카드, 다른 도메인 값은 화면이 따로 조회"""
    signal_ids = [signal.id for signal, _ in on_page]
    marks = {mark.signal_id: mark for mark in await repository.list_marks(session, user_id, signal_ids)}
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
            organization_id=signal.analysis.organization_id if signal.analysis else None,
            article_department=_article_department_out(signal),
            my_marks=_marks_out(marks.get(signal.id)),
            article_url=signal.article_url,
            duplicates=_duplicates_out(signal, members),
            overridden=signal.override is not None,
        )
        for signal, judgment in on_page
    ]


async def get_signal_detail(session: AsyncSession, user_id: UUID, signal_id: UUID) -> SignalDetailOut:
    """펼친 카드 한 장, 근거와 유심히 볼 부분과 참고 사례"""
    today = clock.today_kst()
    signal = await repository.get_analyzed_signal(session, signal_id)
    facts = await repository.get_tier_facts(session, signal_id)
    judgment = signal.judge_feed_tier(today, get_settings().now_window_months, facts)
    card = (await _cards(session, user_id, [(signal, judgment)], today))[0]
    return SignalDetailOut(
        **dict(card),
        evidence_sentence=signal.analysis.evidence_sentence if signal.analysis else None,
        keywords=(signal.analysis.keywords if signal.analysis else None) or [],
    )


async def restore_signal(session: AsyncSession, user_id: UUID, signal_id: UUID) -> RestoreOut:
    """무관이나 담당자가 정한 단계를 되돌려 다시 판정"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    signal = await repository.get_signal_for_update(session, signal_id)
    facts = await repository.get_tier_facts(session, signal_id)
    judgment = signal.judge_tier(today, now_window_months, facts)

    if signal.override is None and judgment.lowered_reason != LoweredReason.IRRELEVANT:
        raise SignalNotRestorableError()

    if signal.override is not None:
        await repository.delete_override(session, signal)
    else:
        await repository.save_restore(session, signal, user_id)
    judgment = signal.judge_feed_tier(today, now_window_months, facts)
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
    facts = await repository.get_tier_facts(session, signal_id)

    if signal.judge_feed_tier(today, now_window_months, facts).tier == tier:
        raise SignalAlreadyInTierError()

    await repository.save_override(session, signal, user_id, tier)
    facts = await repository.get_tier_facts(session, signal_id)
    judgment = signal.judge_feed_tier(today, now_window_months, facts)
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
    await organizations_service.save_user_department(
        session, signal.analysis.organization_id, facility_type, request.name, request.phone, user_id
    )
    return DepartmentUpdateOut(signal_id=signal.id, name=request.name, phone=request.phone)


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

    signal.join_cluster(ids.new_id())
    await repository.save_cluster_edit(session, signal.id, user_id, ClusterAction.SPLIT)
    return ClusterOut(signal_id=signal.id, duplicates=[])


def _representative_key(owned_ids: set[UUID], pair: tuple[Signal, TierJudgment]) -> Any:
    """묶음 안에서 카드로 보일 기사를 고르는 순서"""
    return utils.representative_key(
        pair[0].override is not None, pair[0].id in owned_ids, pair[1].tier, _feed_sort_key(pair)
    )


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


def _open_date(signal: Signal) -> date | None:
    """분석이 읽은 예상 개소일"""
    return signal.analysis.expected_open_date if signal.analysis else None


def _days_until(open_date: date | None, today: date) -> int | None:
    """오늘부터 예상 개소일까지 남은 날"""
    return (open_date - today).days if open_date else None


def _marks_out(mark: SignalMark | None) -> MarksOut:
    """내 표시, 없으면 둘 다 꺼짐"""
    return MarksOut(liked=mark.liked if mark else False, saved=mark.saved if mark else False)


def _article_department_out(signal: Signal) -> ArticleDepartmentOut | None:
    """기사 문장에서 읽은 담당 부서"""
    analysis = signal.analysis

    if analysis is None or not analysis.dept_name:
        return None

    return ArticleDepartmentOut(name=analysis.dept_name, evidence=analysis.dept_evidence)


async def submit_signal(session: AsyncSession, user_id: UUID | None, request: SignalSubmitRequest) -> tuple[UUID, bool]:
    """기사 접수, 기사 id 와 발행일을 아는지 여부"""
    known = await repository.get_signal_by_url(session, request.url)

    if known is not None and not _is_reanalyzable(known):
        raise SignalDuplicateError(known.id)

    values = await _article_values(request)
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

    signal.resubmit(values, clock.now_utc())
    return signal.id, published_at is not None


async def search_news(limit: int, since: datetime | None = None) -> list[str]:
    """제목에 시설 유형과 단계 낱말이 있는 최신 기사 주소"""
    urls: dict[str, None] = {}
    for keyword in utils.NEWS_KEYWORDS:
        for url, title in await naver.search_news(keyword, limit, since):
            if utils.is_article_url(url) and utils.is_keyword_in_title(keyword, title) and utils.is_stage_in_title(title):
                urls.setdefault(url)
    return list(urls)


async def list_match_inputs(
    session: AsyncSession, signal_id: UUID | None = None
) -> list[tuple[UUID, str | None, str | None, str, date]]:
    """조달 대조에 넘길 기사 한 건이나 전체의 대조 값"""
    return await repository.list_match_inputs(session, signal_id)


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
    raw, vectors = await extract_raw(title, body, published_at)
    values, chunks, extracted_date = await asyncio.to_thread(utils.clean_extraction, raw, body)
    return values, chunks, vectors, extracted_date


async def extract_raw(title: str, body: str, published_at: date | None) -> tuple[dict[str, Any], list[list[float]]]:
    """모델 출력 원본과 칸별 청크 임베딩, DB 없이 도는 분석"""
    text = utils.extraction_input(title, body, published_at)
    raw = await bedrock.extract_json(utils.EXTRACTION_SYSTEM, text, utils.EXTRACTION_SCHEMA)
    _, chunks, _ = await asyncio.to_thread(utils.clean_extraction, raw, body)

    if "summary" not in chunks:
        raise ValueError("요약이 없는 추출 결과")

    return raw, await bedrock.embed(list(chunks.values()))


async def accept_collected(session: AsyncSession, url: str) -> CollectedOut:
    """수집 기사를 접수해 분석할 제목과 본문을 돌려줌"""
    accepted = await collect_article(session, url)

    if accepted is None:
        return CollectedOut(signal_id=None)

    signal_id, published_at_known = accepted
    title, body, _, published_at = await read_submitted(session, signal_id)
    return CollectedOut(
        signal_id=signal_id, title=title, body=body, published_at=published_at, published_at_known=published_at_known
    )


async def save_collected_analysis(session: AsyncSession, signal_id: UUID, request: CollectedAnalysisRequest) -> None:
    """적재 람다가 낸 분석을 정리해 저장하고 조달 대조"""
    _, body, _, _ = await read_submitted(session, signal_id)
    values, chunks, extracted_date = await asyncio.to_thread(utils.clean_extraction, request.raw, body)

    if len(chunks) != len(request.vectors):
        raise AnalysisMismatchError()

    published_at = None if request.published_at_known else extracted_date
    await save_analysis(session, signal_id, values, chunks, request.vectors, published_at)
    await bids_service.match_signals(session, await list_match_inputs(session, signal_id))
    await record_ingest(session, signal_id, request.latency_ms, None)
    return None


async def fail_collected(session: AsyncSession, signal_id: UUID, reason: str) -> None:
    """적재 람다가 알린 분석 실패 기록"""
    await fail_analysis(session, signal_id)
    await record_ingest(session, signal_id, None, reason)
    return None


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

    signal.correct_published_at(published_at, clock.today_kst())
    org_name = values["org_name"]
    organization_id = await organizations_service.get_or_create_organization(session, org_name) if org_name else None
    rows = [(slot, chunk, vector) for (slot, chunk), vector in zip(chunks.items(), vectors, strict=True)]
    await repository.save_analysis(session, signal_id, values | {"organization_id": organization_id})
    await cases_service.replace_signal_chunks(session, signal_id, rows)
    candidates = await cases_repository.list_eval_embeddings(session, signal.article_url)
    query = dict(zip(chunks, vectors, strict=True))
    case_ids = await asyncio.to_thread(utils.rank_similar_cases, query, candidates, _SIMILAR_CASE_COUNT)
    await cases_service.replace_similar_cases(session, signal_id, case_ids)
    window = timedelta(days=utils.DUPLICATE_WINDOW_DAYS)
    nearby = await repository.list_duplicate_candidates(
        session, signal_id, signal.published_at - window, signal.published_at + window
    )
    duplicate_id = await asyncio.to_thread(utils.nearest_duplicate, vectors, nearby)

    if duplicate_id is not None:
        signal.join_cluster((await repository.get_signal(session, duplicate_id)).cluster_id)
        await repository.save_cluster_edit(session, signal_id, None, ClusterAction.AUTO)
    signal.finish_analysis()


async def record_ingest(session: AsyncSession, signal_id: UUID, latency_ms: int | None, error_reason: str | None) -> None:
    """적재 한 번의 걸린 시간이나 실패 사유 기록"""
    await repository.save_ingest(session, signal_id, latency_ms, error_reason, clock.now_utc())
    return None


async def fail_analysis(session: AsyncSession, signal_id: UUID) -> None:
    """기사의 분석 상태를 실패로 기록"""
    (await repository.lock_signal(session, signal_id)).fail_analysis()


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
