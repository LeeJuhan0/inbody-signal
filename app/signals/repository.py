from datetime import date, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import Select, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth.models import User
from app.bids.models import BidNotice
from app.cases import utils as cases_utils
from app.cases.models import SignalSimilarCase
from app.cases.models import SignalChunk, SignalEval
from app.core.exceptions import SignalNotFoundError
from app.signals.enums import AnalysisStatus, ClusterAction, Tier
from app.signals.models import (
    SignalIngest,
    Signal,
    SignalAnalysis,
    SignalAnalysisHistory,
    SignalClusterEdit,
    SignalMark,
    SignalOverride,
    SignalRestore,
)


def _analyzed_signals() -> Select[tuple[Signal]]:
    """분석이 끝난 기사와 판정용 관계를 읽는 조회"""
    return (
        select(Signal)
        .where(Signal.analysis_status == AnalysisStatus.DONE)
        .options(
            joinedload(Signal.analysis),
            joinedload(Signal.restore),
            joinedload(Signal.override).joinedload(SignalOverride.set_by),
            joinedload(Signal.procurement),
            joinedload(Signal.deal),
        )
    )


async def get_analyzed_signal(session: AsyncSession, signal_id: UUID) -> Signal:
    """분석이 끝난 기사 한 건, 없거나 분석 중이면 예외"""
    signal = (await session.scalars(_analyzed_signals().where(Signal.id == signal_id))).unique().one_or_none()

    if signal is None:
        raise SignalNotFoundError()

    return signal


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


async def list_analyzed_signals(session: AsyncSession, facility_type: str | None) -> list[Signal]:
    """분석이 끝난 기사와 판정용 관계 조회"""
    statement = _analyzed_signals()

    if facility_type is not None:
        statement = statement.where(Signal.analysis.has(SignalAnalysis.facility_type == facility_type))
    return list((await session.scalars(statement)).unique())


async def list_marks(session: AsyncSession, user_id: UUID, signal_ids: list[UUID]) -> list[SignalMark]:
    """한 사용자가 기사들에 남긴 표시"""
    statement = select(SignalMark).where(SignalMark.user_id == user_id, SignalMark.signal_id.in_(signal_ids))
    return list(await session.scalars(statement))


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


async def get_signal(session: AsyncSession, signal_id: UUID) -> Signal:
    """id로 기사 조회, 없으면 예외"""
    signal = await session.get(Signal, signal_id)

    if signal is None:
        raise SignalNotFoundError()

    return signal


async def get_signal_for_update(session: AsyncSession, signal_id: UUID) -> Signal:
    """판정용 관계와 함께 기사 잠금 조회"""
    await session.execute(select(Signal.id).where(Signal.id == signal_id).with_for_update())
    statement = (
        select(Signal)
        .where(Signal.id == signal_id)
        .options(
            joinedload(Signal.analysis),
            joinedload(Signal.restore),
            joinedload(Signal.override).joinedload(SignalOverride.set_by),
            joinedload(Signal.procurement),
            joinedload(Signal.deal),
        )
    )
    signal = (await session.scalars(statement)).unique().one_or_none()

    if signal is None:
        raise SignalNotFoundError()

    return signal


async def save_restore(session: AsyncSession, signal: Signal, restored_by_id: UUID) -> SignalRestore:
    """무관 되돌리기 기록 저장"""
    restore = SignalRestore(signal_id=signal.id, restored_by_id=restored_by_id)
    signal.set_restore(restore)
    await session.flush()
    return restore


async def save_override(session: AsyncSession, signal: Signal, set_by: User, tier: Tier) -> None:
    """담당자가 정한 단계를 새로 저장"""
    await delete_override(session, signal)
    signal.set_override(SignalOverride(signal_id=signal.id, set_by_id=set_by.id, set_by=set_by, tier=tier))
    await session.flush()
    return None


async def delete_override(session: AsyncSession, signal: Signal) -> None:
    """담당자가 정한 단계 삭제"""
    if signal.override is not None:
        await session.delete(signal.override)
        signal.set_override(None)
        await session.flush()
    return None


async def get_signal_by_url(session: AsyncSession, article_url: str) -> Signal | None:
    """기사 주소로 기사 조회"""
    return (await session.scalars(select(Signal).where(Signal.article_url == article_url))).one_or_none()


async def list_known_urls(session: AsyncSession, urls: list[str]) -> set[str]:
    """주어진 주소 가운데 이미 저장된 기사 주소"""
    return set(await session.scalars(select(Signal.article_url).where(Signal.article_url.in_(urls))))


async def insert_signal(session: AsyncSession, values: dict[str, Any]) -> UUID | None:
    """새 기사 저장, 주소가 이미 있으면 None"""
    statement = insert(Signal).values(**values).on_conflict_do_nothing(index_elements=["article_url"])
    return await session.scalar(statement.returning(Signal.id))


async def lock_signal(session: AsyncSession, signal_id: UUID) -> Signal:
    """기사 행을 잠그고 최신 값으로 조회"""
    statement = select(Signal).where(Signal.id == signal_id).with_for_update()
    signal = (await session.scalars(statement.execution_options(populate_existing=True))).one_or_none()

    if signal is None:
        raise SignalNotFoundError()

    return signal


async def save_analysis(
    session: AsyncSession, signal_id: UUID, values: dict[str, Any], chunks: list[tuple[str, str, list[float]]]
) -> None:
    """분석 값과 이력, 청크를 새로 저장"""
    await session.execute(delete(SignalChunk).where(SignalChunk.signal_id == signal_id))
    await session.execute(delete(SignalAnalysis).where(SignalAnalysis.signal_id == signal_id))
    session.add(SignalAnalysis(signal_id=signal_id, **values))
    session.add(SignalAnalysisHistory(signal_id=signal_id, **values))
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


async def list_match_inputs(
    session: AsyncSession, signal_id: UUID | None
) -> list[tuple[UUID, str | None, str | None, str, date]]:
    """조달 대조에 쓰는 기사 id 기관 시설 유형 제목 발행일"""
    statement = select(
        Signal.id, SignalAnalysis.org_name, SignalAnalysis.facility_type, Signal.title, Signal.published_at
    ).join(SignalAnalysis, SignalAnalysis.signal_id == Signal.id)

    if signal_id is not None:
        statement = statement.where(Signal.id == signal_id)
    return [tuple(row) for row in await session.execute(statement.order_by(Signal.id))]


async def count_submissions_since(session: AsyncSession, user_id: UUID, since: datetime) -> int:
    """사용자가 그 시각 뒤에 넣은 기사 수"""
    statement = select(func.count()).where(Signal.submitted_by_id == user_id, Signal.created_at > since)
    return await session.scalar(statement) or 0


async def list_duplicate_candidates(
    session: AsyncSession, signal_id: UUID, published_from: date, published_to: date
) -> dict[UUID, list[list[float]]]:
    """발행일이 가까운 분석 끝난 다른 기사의 청크 임베딩"""
    statement = (
        select(SignalChunk.signal_id, SignalChunk.embedding)
        .join(Signal, Signal.id == SignalChunk.signal_id)
        .where(
            Signal.id != signal_id,
            Signal.analysis_status == AnalysisStatus.DONE,
            Signal.published_at.between(published_from, published_to),
            SignalChunk.embedding.is_not(None),
            SignalChunk.slot.in_(cases_utils.CHUNK_SLOTS),
        )
    )
    embeddings: dict[UUID, list[list[float]]] = {}
    for other_id, embedding in await session.execute(statement):
        embeddings.setdefault(other_id, []).append(list(embedding))
    return embeddings


async def list_cluster_members(session: AsyncSession, cluster_ids: list[UUID]) -> list[Signal]:
    """묶음들에 든 분석 끝난 기사를 최근 발행 순으로"""
    statement = (
        select(Signal)
        .where(Signal.cluster_id.in_(cluster_ids), Signal.analysis_status == AnalysisStatus.DONE)
        .order_by(Signal.published_at.desc(), Signal.id.desc())
    )
    return list(await session.scalars(statement))


async def move_cluster(session: AsyncSession, cluster_id: UUID, target_cluster_id: UUID) -> None:
    """한 묶음의 기사를 모두 다른 묶음으로 옮김"""
    await session.execute(update(Signal).where(Signal.cluster_id == cluster_id).values(cluster_id=target_cluster_id))
    return None


async def save_cluster_edit(session: AsyncSession, signal_id: UUID, user_id: UUID | None, action: ClusterAction) -> None:
    """기사가 묶이거나 빠진 기록 저장"""
    session.add(SignalClusterEdit(signal_id=signal_id, user_id=user_id, action=action))
    await session.flush()
    return None


async def save_ingest(session: AsyncSession, signal_id: UUID, latency_ms: int | None, error_reason: str | None, now: datetime) -> None:
    """기사의 적재 시도 결과를 새로 넣거나 덮어쓰기"""
    ingest = await session.get(SignalIngest, signal_id) or SignalIngest(signal_id=signal_id)
    ingest.record(latency_ms, error_reason, now)
    session.add(ingest)
    await session.flush()
    return None
