from typing import Any
from uuid import UUID

from sqlalchemy import column, table, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.cases import utils
from app.cases.exceptions import CaseNotFoundError
from app.cases.models import SignalSimilarCase
from app.cases.models import SignalChunk, SignalEval, SimEval


async def get_case(session: AsyncSession, case_id: UUID) -> SignalEval:
    """평가 사례 한 건, 없으면 예외"""
    signal_eval = await session.get(SignalEval, case_id)

    if signal_eval is None:
        raise CaseNotFoundError()

    return signal_eval


async def find_case_article(session: AsyncSession, signal_id: UUID | None) -> tuple[str | None, str | None]:
    """사례의 원 기사 본문과 언론사, 없으면 둘 다 None"""
    signals = table("signals", column("id"), column("body"), column("publisher"))
    row = (await session.execute(select(signals.c.body, signals.c.publisher).where(signals.c.id == signal_id))).one_or_none()
    return (row[0], row[1]) if row else (None, None)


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


async def list_evals_by_urls(session: AsyncSession, urls: list[str]) -> list[SignalEval]:
    """주어진 주소로 이미 있는 평가 데이터 행"""
    return list(await session.scalars(select(SignalEval).where(SignalEval.article_url.in_(urls))))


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


async def list_embedded_eval_chunks(session: AsyncSession, excluded_url: str) -> list[SignalChunk]:
    """평가 데이터에 딸린 임베딩 있는 청크, 같은 기사는 제외"""
    statement = (
        select(SignalChunk)
        .join(SignalEval, _chunk_of_eval())
        .where(
            SignalChunk.embedding.is_not(None),
            SignalChunk.slot.in_(utils.CHUNK_SLOTS),
            SignalEval.article_url != excluded_url,
        )
    )
    return list(await session.scalars(statement))


async def list_evals(session: AsyncSession) -> list[SignalEval]:
    """평가 데이터 전부를 본문 빼고 발행일 주소 순으로"""
    statement = select(SignalEval).options(defer(SignalEval.body))
    return list(await session.scalars(statement.order_by(SignalEval.published_at, SignalEval.article_url)))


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


async def list_noticed_evals(session: AsyncSession, facility_types: list[str]) -> list[SignalEval]:
    """시설 유형이 맞고 공고가 연결된 평가 데이터 행"""
    statement = select(SignalEval).where(
        SignalEval.facility_type.in_(facility_types), SignalEval.bid_notice_no.is_not(None)
    )
    return list(await session.scalars(statement))


async def list_similar_cases(session: AsyncSession, signal_id: UUID) -> list[SignalEval]:
    """기사에 구해 둔 참고 사례를 순위대로"""
    statement = (
        select(SignalEval)
        .join(SignalSimilarCase, SignalSimilarCase.signal_eval_id == SignalEval.id)
        .where(SignalSimilarCase.signal_id == signal_id)
        .order_by(SignalSimilarCase.rank)
    )
    return list(await session.scalars(statement))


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
