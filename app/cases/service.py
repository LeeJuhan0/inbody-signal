import asyncio
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.cases import repository, utils
from app.cases.models import SignalEval
from app.cases.schemas import (
    CaseOut,
    CaseResultOut,
    ChunksOut,
    HighlightOut,
    PriceRangeOut,
    SignalChunksOut,
    SimilarCaseOut,
    SimilarOut,
    WatchPointOut,
)
from app.clients import bedrock
from app.core import clock
from app.core.schemas import ItemsData
from app.feed.enums import CaseOutcome, WatchPointType


async def get_case(session: AsyncSession, case_id: UUID) -> CaseOut:
    """참고 사례의 저장된 본문과 결과"""
    signal_eval, signal_body, signal_publisher, notice = await repository.get_case(session, case_id)
    body = signal_eval.body or signal_body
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
        publisher=signal_eval.publisher or signal_publisher,
        published_at=signal_eval.published_at,
        org_name=signal_eval.org_name,
        facility_type=signal_eval.facility_type,
        outcome=utils.case_outcome(signal_eval.label, signal_eval.neg_reason),
        article_url=signal_eval.article_url,
        body=body,
        highlights=[
            HighlightOut(slot=utils.EMPTY_CHUNK_NAMES[slot][0], start=start, end=end)
            for slot, start, end in utils.find_highlights(body, slot_texts)
            if slot in utils.EMPTY_CHUNK_NAMES
        ],
        result=result,
        notes=[f"기사에서 공고까지 {days}일 걸렸다."] if days is not None else [],
    )


async def list_signal_chunks(session: AsyncSession, signal_ids: list[UUID]) -> ItemsData[SignalChunksOut]:
    """기사별 칸별 청크 문장"""
    texts = {(chunk.signal_id, chunk.slot): chunk.text for chunk in await repository.list_chunks(session, signal_ids)}
    return ItemsData(
        items=[
            SignalChunksOut(
                signal_id=signal_id,
                chunks=ChunksOut(**{slot: texts.get((signal_id, slot)) for slot in ChunksOut.model_fields}),
            )
            for signal_id in signal_ids
        ]
    )


async def list_price_ranges(session: AsyncSession, facility_types: list[str]) -> ItemsData[PriceRangeOut]:
    """과거 공고 예산이 있는 시설 유형의 금액 범위"""
    ranges = await repository.list_price_ranges(session, facility_types)
    return ItemsData(
        items=[
            PriceRangeOut(facility_type=facility_type, min_krw=low, max_krw=high, case_count=count)
            for facility_type, (low, high, count) in ranges.items()
        ]
    )


async def get_similar(session: AsyncSession, signal_id: UUID) -> SimilarOut:
    """기사의 참고 사례와 유심히 볼 부분"""
    cases = await repository.list_similar_cases(session, signal_id)
    filled_slots = {chunk.slot for chunk in await repository.list_chunks(session, [signal_id])}
    return SimilarOut(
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
        watch_points=_watch_points(filled_slots, [signal_eval for signal_eval, _ in cases]),
    )


def _watch_points(filled_slots: set[str], cases: list[SignalEval]) -> list[WatchPointOut]:
    """빈 칸, 음성 이웃 순 알릴 점"""
    points = [
        WatchPointOut(type=WatchPointType.EMPTY_CHUNK, slot=slot, message=f"{subject} 기사에 없습니다. 기관에 확인하세요.")
        for field, (slot, subject) in utils.EMPTY_CHUNK_NAMES.items()
        if field not in filled_slots
    ]
    nearest_outcome = utils.case_outcome(cases[0].label, cases[0].neg_reason) if cases else None

    if nearest_outcome in (CaseOutcome.POST_OPENING, CaseOutcome.NO_NOTICE, CaseOutcome.ITEM_MISMATCH):
        message = f"가장 비슷한 사례 \"{cases[0].article_title}\"의 결과는 {utils.OUTCOME_LABELS[nearest_outcome]}입니다."
        points.append(WatchPointOut(type=WatchPointType.NEGATIVE_NEIGHBOR, slot=None, message=message))
    return points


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


_EVALUATION_RUN_COUNT = 200


_MIN_EVALUATION_CASES = 10
