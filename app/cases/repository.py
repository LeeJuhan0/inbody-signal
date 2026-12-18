from typing import Any
from uuid import UUID

from sqlalchemy import column, table, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bids.models import BidNotice
from app.cases import utils
from app.cases.exceptions import CaseNotFoundError
from app.cases.models import SignalSimilarCase
from app.cases.models import SignalChunk, SignalEval, SimEval


async def get_case(session: AsyncSession, case_id: UUID) -> tuple[SignalEval, str | None, str | None, BidNotice | None]:
    """평가 사례와 원 기사 본문, 언론사, 공고 조회"""
    signals = table("signals", column("id"), column("body"), column("publisher"))
    statement = (
        select(SignalEval, signals.c.body, signals.c.publisher, BidNotice)
        .outerjoin(signals, signals.c.id == SignalEval.signal_id)
        .outerjoin(BidNotice, BidNotice.bid_notice_no == SignalEval.bid_notice_no)
        .where(SignalEval.id == case_id)
    )
    row = (await session.execute(statement)).one_or_none()

    if row is None:
        raise CaseNotFoundError()

    return row[0], row[1], row[2], row[3]


async def list_eval_chunks(session: AsyncSession, signal_eval_id: UUID) -> list[SignalChunk]:
    """평가 데이터 행에 딸린 청크"""
    return list(await session.scalars(select(SignalChunk).where(SignalChunk.signal_eval_id == signal_eval_id)))


async def get_signal_eval(session: AsyncSession, signal_id: UUID) -> SignalEval | None:
    """기사에서 환류된 평가 데이터 행"""
    return (await session.scalars(select(SignalEval).where(SignalEval.signal_id == signal_id))).one_or_none()


async def save_signal_eval(session: AsyncSession, signal_eval: SignalEval) -> None:
    """평가 데이터 행과 원 기사의 청크 사본 저장"""
    session.add(signal_eval)
    await session.flush()
    chunks = await session.scalars(select(SignalChunk).where(SignalChunk.signal_id == signal_eval.signal_id))
    session.add_all(
        SignalChunk(signal_eval_id=signal_eval.id, slot=chunk.slot, text=chunk.text, embedding=chunk.embedding)
        for chunk in chunks.all()
    )
    return None


async def delete_signal_eval(session: AsyncSession, signal_eval: SignalEval) -> None:
    """평가 데이터 행과 딸린 청크, 참고 사례 연결 삭제"""
    await session.execute(delete(SignalSimilarCase).where(SignalSimilarCase.signal_eval_id == signal_eval.id))
    await session.execute(delete(SignalChunk).where(SignalChunk.signal_eval_id == signal_eval.id))
    await session.delete(signal_eval)
    await session.flush()
    return None


async def list_eval_urls(session: AsyncSession) -> set[str]:
    """평가 데이터에 이미 있는 기사 주소"""
    return set(await session.scalars(select(SignalEval.article_url)))


async def save_imported_eval(
    session: AsyncSession, values: dict[str, Any], chunks: list[tuple[str, str, list[float] | None]]
) -> None:
    """가져온 평가 데이터 행과 청크 저장"""
    signal_eval = SignalEval(**values)
    session.add(signal_eval)
    await session.flush()
    session.add_all(
        SignalChunk(signal_eval_id=signal_eval.id, slot=slot, text=text, embedding=embedding)
        for slot, text, embedding in chunks
    )
    return None


def _chunk_of_eval() -> Any:
    """평가 데이터 자신의 청크이거나 그 기사의 청크인 조건"""
    return or_(SignalChunk.signal_eval_id == SignalEval.id, SignalChunk.signal_id == SignalEval.signal_id)


async def list_eval_embeddings(session: AsyncSession, excluded_url: str) -> dict[UUID, list[list[float]]]:
    """평가 데이터의 사례별 청크 임베딩, 같은 기사는 제외"""
    statement = (
        select(SignalEval.id, SignalChunk.embedding)
        .join(SignalChunk, _chunk_of_eval())
        .where(
            SignalChunk.embedding.is_not(None),
            SignalChunk.slot.in_(utils.CHUNK_SLOTS),
            SignalEval.article_url != excluded_url,
        )
    )
    embeddings: dict[UUID, list[list[float]]] = {}
    for signal_eval_id, embedding in await session.execute(statement):
        embeddings.setdefault(signal_eval_id, []).append(list(embedding))
    return embeddings


async def list_eval_labels(session: AsyncSession) -> list[tuple[UUID, Any]]:
    """평가 데이터의 id 와 라벨을 발행일 주소 순으로"""
    statement = select(SignalEval.id, SignalEval.label).order_by(SignalEval.published_at, SignalEval.article_url)
    return [(case_id, label) for case_id, label in await session.execute(statement)]


async def list_eval_slot_similarities(session: AsyncSession) -> list[tuple[UUID, UUID, float]]:
    """사례 쌍과 칸마다 가장 가까운 청크의 코사인 유사도"""
    owned = (
        select(SignalEval.id.label("case_id"), SignalChunk.slot, SignalChunk.embedding)
        .join(SignalChunk, _chunk_of_eval())
        .where(SignalChunk.embedding.is_not(None), SignalChunk.slot.in_(utils.CHUNK_SLOTS))
    )
    left, right = owned.cte("left_chunks"), owned.cte("right_chunks")
    similarity = func.max(1 - left.c.embedding.cosine_distance(right.c.embedding))
    statement = (
        select(left.c.case_id, right.c.case_id, similarity)
        .join(right, left.c.case_id != right.c.case_id)
        .group_by(left.c.case_id, right.c.case_id, left.c.slot)
    )
    return [(case_id, other_id, value) for case_id, other_id, value in await session.execute(statement)]


async def save_sim_eval(session: AsyncSession, values: dict[str, Any]) -> None:
    """참고 사례 검색 평가 실행 한 번 저장"""
    session.add(SimEval(**values))
    await session.flush()
    return None


async def list_chunks(session: AsyncSession, signal_ids: list[UUID]) -> list[SignalChunk]:
    """기사들의 청크 문장"""
    statement = select(SignalChunk).where(SignalChunk.signal_id.in_(signal_ids))
    return list(await session.scalars(statement))


async def list_price_ranges(session: AsyncSession, facility_types: list[str]) -> dict[str, tuple[int, int, int]]:
    """시설 유형별 과거 공고 예산 최소 최대 건수"""
    statement = (
        select(SignalEval.facility_type, func.min(BidNotice.budget_krw), func.max(BidNotice.budget_krw), func.count())
        .join(BidNotice, BidNotice.bid_notice_no == SignalEval.bid_notice_no)
        .where(SignalEval.facility_type.in_(facility_types), BidNotice.budget_krw.is_not(None))
        .group_by(SignalEval.facility_type)
    )
    return {facility_type: (low, high, count) for facility_type, low, high, count in await session.execute(statement)}


async def list_similar_cases(session: AsyncSession, signal_id: UUID) -> list[tuple[SignalEval, BidNotice | None]]:
    """기사에 구해 둔 참고 사례와 공고를 순위대로"""
    statement = (
        select(SignalEval, BidNotice)
        .join(SignalSimilarCase, SignalSimilarCase.signal_eval_id == SignalEval.id)
        .outerjoin(BidNotice, BidNotice.bid_notice_no == SignalEval.bid_notice_no)
        .where(SignalSimilarCase.signal_id == signal_id)
        .order_by(SignalSimilarCase.rank)
    )
    return [(signal_eval, notice) for signal_eval, notice in await session.execute(statement)]


async def replace_signal_chunks(session: AsyncSession, signal_id: UUID, chunks: list[tuple[str, str, list[float]]]) -> None:
    """기사의 청크와 임베딩을 지우고 새로 저장"""
    await session.execute(delete(SignalChunk).where(SignalChunk.signal_id == signal_id))
    session.add_all(
        SignalChunk(signal_id=signal_id, slot=slot, text=text, embedding=embedding) for slot, text, embedding in chunks
    )
    await session.flush()
    return None


async def replace_similar_cases(session: AsyncSession, signal_id: UUID, case_ids: list[UUID]) -> None:
    """기사의 참고 사례를 순위대로 다시 저장"""
    await session.execute(delete(SignalSimilarCase).where(SignalSimilarCase.signal_id == signal_id))
    session.add_all(
        SignalSimilarCase(signal_id=signal_id, rank=rank, signal_eval_id=case_id)
        for rank, case_id in enumerate(case_ids, start=1)
    )
    await session.flush()
    return None
