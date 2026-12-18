import asyncio
from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.bids import repository as bids_repository
from app.bids.models import BidNotice
from app.cases import repository, utils
from app.cases.models import SignalEval
from app.cases.schemas import (
    CaseOut,
    CaseResultOut,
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
from app.deals.enums import PurchaseRoute
from app.feed.enums import CaseOutcome, EvalLabel, LabelSource, WatchPointType


async def get_case(session: AsyncSession, case_id: UUID) -> CaseOut:
    """참고 사례의 저장된 본문과 결과"""
    signal_eval = await repository.get_case(session, case_id)
    signal_body, signal_publisher = await repository.find_case_article(session, signal_eval.signal_id)
    notice = (await _notices(session, [signal_eval])).get(signal_eval.bid_notice_no)
    body = signal_eval.body or signal_body
    slot_texts = {chunk.slot: chunk.text for chunk in await repository.list_eval_chunks(session, signal_eval.id)}
    days = utils.lead_days(signal_eval.published_at, signal_eval.notice_date)
    result = None

    if signal_eval.bid_notice_no is not None:
        result = CaseResultOut.of(signal_eval, notice, utils.winner_type(signal_eval.win_result))
    return CaseOut.of(
        signal_eval,
        signal_eval.publisher or signal_publisher,
        utils.case_outcome(signal_eval.label, signal_eval.neg_reason),
        body,
        [
            HighlightOut.of(utils.EMPTY_CHUNK_NAMES[slot][0], start, end)
            for slot, start, end in utils.find_highlights(body, slot_texts)
            if slot in utils.EMPTY_CHUNK_NAMES
        ],
        result,
        [f"기사에서 공고까지 {days}일 걸렸다."] if days is not None else [],
    )


async def list_signal_chunks(session: AsyncSession, signal_ids: list[UUID]) -> ItemsData[SignalChunksOut]:
    """기사별 칸별 청크 문장"""
    texts: dict[UUID, dict[str, str]] = {}
    for chunk in await repository.list_chunks(session, signal_ids):
        texts.setdefault(chunk.signal_id, {})[chunk.slot] = chunk.text
    return ItemsData.of([SignalChunksOut.of(signal_id, texts.get(signal_id, {})) for signal_id in signal_ids])


async def list_price_ranges(session: AsyncSession, facility_types: list[str]) -> ItemsData[PriceRangeOut]:
    """과거 공고 예산이 있는 시설 유형의 금액 범위"""
    evals = await repository.list_noticed_evals(session, facility_types)
    notices = await _notices(session, evals)
    budgets: dict[str, list[int]] = {}
    for signal_eval in evals:
        notice = notices.get(signal_eval.bid_notice_no)

        if notice is not None and notice.budget_krw is not None:
            budgets.setdefault(signal_eval.facility_type, []).append(notice.budget_krw)
    return ItemsData.of(
        [
            PriceRangeOut.of(facility_type, min(budgets[facility_type]), max(budgets[facility_type]), len(budgets[facility_type]))
            for facility_type in dict.fromkeys(facility_types)
            if facility_type in budgets
        ]
    )


async def _notices(session: AsyncSession, evals: list[SignalEval]) -> dict[str | None, BidNotice]:
    """평가 데이터 행들에 연결된 공고를 공고번호로 찾기"""
    notice_nos = [signal_eval.bid_notice_no for signal_eval in evals if signal_eval.bid_notice_no]
    return {notice.bid_notice_no: notice for notice in await bids_repository.list_notices(session, notice_nos)}


async def get_similar(session: AsyncSession, signal_id: UUID) -> SimilarOut:
    """기사의 참고 사례와 유심히 볼 부분"""
    cases = await repository.list_similar_cases(session, signal_id)
    notices = await _notices(session, cases)
    filled_slots = {chunk.slot for chunk in await repository.list_chunks(session, [signal_id])}
    return SimilarOut.of(
        [
            SimilarCaseOut.of(
                signal_eval,
                notices.get(signal_eval.bid_notice_no),
                utils.case_outcome(signal_eval.label, signal_eval.neg_reason),
                utils.lead_days(signal_eval.published_at, signal_eval.notice_date),
            )
            for signal_eval in cases
        ],
        _watch_points(filled_slots, cases),
    )


def _watch_points(filled_slots: set[str], cases: list[SignalEval]) -> list[WatchPointOut]:
    """빈 칸, 음성 이웃 순 알릴 점"""
    points = [
        WatchPointOut.of(WatchPointType.EMPTY_CHUNK, slot, f"{subject} 기사에 없습니다. 기관에 확인하세요.")
        for field, (slot, subject) in utils.EMPTY_CHUNK_NAMES.items()
        if field not in filled_slots
    ]
    nearest_outcome = utils.case_outcome(cases[0].label, cases[0].neg_reason) if cases else None

    if nearest_outcome in (CaseOutcome.POST_OPENING, CaseOutcome.NO_NOTICE, CaseOutcome.ITEM_MISMATCH):
        message = f"가장 비슷한 사례 \"{cases[0].article_title}\"의 결과는 {utils.OUTCOME_LABELS[nearest_outcome]}입니다."
        points.append(WatchPointOut.of(WatchPointType.NEGATIVE_NEIGHBOR, None, message))
    return points


async def import_research_evals(
    session: AsyncSession,
    rows: list[Mapping[str, Any]],
    chunks: Mapping[int, list[tuple[str, str]]],
    embeddings: Mapping[str, list[float]],
) -> int:
    """연구용 평가 데이터에서 아직 없는 행만 가져오기"""
    known = await repository.list_evals_by_urls(session, [row["article_url"] for row in rows])
    known_urls = {signal_eval.article_url for signal_eval in known}
    new_rows = [row for row in rows if row["article_url"] not in known_urls]
    for row in new_rows:
        row_chunks = [(slot, text, embeddings.get(text)) for slot, text in chunks.get(row["id"], [])]
        await repository.save_imported_eval(session, utils.research_eval_values(row), row_chunks)
    return len(new_rows)


async def run_similarity_evaluation(session: AsyncSession) -> dict[str, float | int] | None:
    """평가 데이터 전체로 참고 사례 검색 평가를 돌려 저장"""
    labels = {signal_eval.id: signal_eval.label for signal_eval in await repository.list_evals(session)}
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


async def sync_purchase_eval(
    session: AsyncSession,
    signal_id: UUID,
    is_purchased: bool,
    purchase_route: PurchaseRoute,
    bid_notice_no: str | None,
    article_values: dict[str, Any],
) -> tuple[bool, EvalLabel | None]:
    """영업 결과의 구매 여부에 맞춰 평가 행을 넣거나 고치거나 지우기"""
    signal_eval = await repository.get_signal_eval(session, signal_id)

    if signal_eval is not None and signal_eval.label_source != LabelSource.DEAL_RESULT:
        return False, signal_eval.label

    if not is_purchased:
        if signal_eval is not None:
            await repository.delete_signal_eval(session, signal_eval)
        return False, None

    if signal_eval is not None:
        signal_eval.update_purchase(purchase_route, bid_notice_no)
        return False, signal_eval.label

    await repository.save_signal_eval(
        session,
        SignalEval(
            signal_id=signal_id,
            label=EvalLabel.POSITIVE,
            bid_notice_no=bid_notice_no,
            confirmed_at=clock.today_kst(),
            purchase_route=purchase_route,
            label_source=LabelSource.DEAL_RESULT,
            **article_values,
        ),
    )
    return True, EvalLabel.POSITIVE


async def replace_signal_chunks(session: AsyncSession, signal_id: UUID, chunks: list[tuple[str, str, list[float]]]) -> None:
    """기사의 청크와 임베딩을 새로 저장"""
    await repository.replace_signal_chunks(session, signal_id, chunks)
    return None


async def replace_similar_cases(session: AsyncSession, signal_id: UUID, case_ids: list[UUID]) -> None:
    """기사의 참고 사례를 순위대로 다시 저장"""
    await repository.replace_similar_cases(session, signal_id, case_ids)
    return None
