from datetime import date, datetime
from uuid import UUID

from sqlalchemy import Select, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.admin.models import DailySignalStat, DailyUserStat
from app.auth.models import User
from app.bids.models import SignalProcurement
from app.cases.models import SignalEval, SimEval
from app.deals.enums import DealStage
from app.deals.models import Deal, DealResult, DealStageHistory
from app.inquiries.enums import InquiryStatus
from app.inquiries.models import Inquiry
from app.signals.enums import AnalysisStatus
from app.signals.enums import ClusterAction
from app.signals.models import Signal, SignalAnalysis, SignalClusterEdit, SignalIngest, SignalRestore

type DealFact = tuple[Deal, str, Signal, SignalAnalysis | None, date | None, DealResult | None]


async def list_signals_created(session: AsyncSession, start: datetime, end: datetime) -> list[Signal]:
    """기간에 올라온 분석 끝난 기사와 판정용 관계"""
    statement = (
        select(Signal)
        .where(Signal.analysis_status == AnalysisStatus.DONE, Signal.created_at >= start, Signal.created_at < end)
        .options(
            joinedload(Signal.analysis),
            joinedload(Signal.restore),
            joinedload(Signal.procurement),
            joinedload(Signal.deal).joinedload(Deal.owner),
        )
    )
    return list((await session.scalars(statement)).unique())


async def list_restore_times(session: AsyncSession, start: datetime, end: datetime) -> list[datetime]:
    """기간에 무관을 되돌린 시각"""
    statement = select(SignalRestore.created_at).where(SignalRestore.created_at >= start, SignalRestore.created_at < end)
    return list(await session.scalars(statement))


async def count_cluster_edits(session: AsyncSession, start: datetime, end: datetime) -> dict[ClusterAction, int]:
    """기간에 기사가 묶이거나 빠진 횟수를 경로별로"""
    statement = (
        select(SignalClusterEdit.action, func.count())
        .where(SignalClusterEdit.created_at >= start, SignalClusterEdit.created_at < end)
        .group_by(SignalClusterEdit.action)
    )
    return {action: count for action, count in await session.execute(statement)}


async def list_inquiry_times(session: AsyncSession, start: datetime, end: datetime) -> list[datetime]:
    """기간에 들어온 문의의 작성 시각"""
    statement = select(Inquiry.created_at).where(Inquiry.created_at >= start, Inquiry.created_at < end)
    return list(await session.scalars(statement))


async def list_claims(session: AsyncSession, start: datetime, end: datetime) -> list[tuple[UUID, datetime]]:
    """기간에 담당 지정한 사람과 시각"""
    statement = select(Deal.owner_id, Deal.created_at).where(Deal.created_at >= start, Deal.created_at < end)
    return [(owner_id, created_at) for owner_id, created_at in await session.execute(statement)]


async def list_stage_changes(session: AsyncSession, start: datetime, end: datetime) -> list[tuple[UUID, datetime]]:
    """기간에 단계를 바꾼 사람과 시각, 담당 지정 제외"""
    statement = select(DealStageHistory.changed_by_id, DealStageHistory.entered_at).where(
        DealStageHistory.entered_at >= start,
        DealStageHistory.entered_at < end,
        DealStageHistory.stage != DealStage.ASSIGNED,
    )
    return [(user_id, entered_at) for user_id, entered_at in await session.execute(statement)]


async def list_closings(session: AsyncSession, start: datetime, end: datetime) -> list[tuple[UUID, datetime, bool, int | None]]:
    """기간에 처음 기록된 결과의 담당자, 시각, 수주 여부, 금액"""
    statement = (
        select(Deal.owner_id, DealResult.created_at, DealResult.inbody_won, DealResult.contract_amount_krw)
        .join(Deal, Deal.id == DealResult.deal_id)
        .where(DealResult.created_at >= start, DealResult.created_at < end)
    )
    return [(owner_id, created_at, won, amount) for owner_id, created_at, won, amount in await session.execute(statement)]


async def replace_stats(
    session: AsyncSession,
    first_day: date,
    last_day: date,
    signal_stats: list[DailySignalStat],
    user_stats: list[DailyUserStat],
) -> None:
    """기간의 일별 통계를 지우고 새로 넣기"""
    await session.execute(
        delete(DailySignalStat).where(DailySignalStat.stat_date >= first_day, DailySignalStat.stat_date <= last_day)
    )
    await session.execute(
        delete(DailyUserStat).where(DailyUserStat.stat_date >= first_day, DailyUserStat.stat_date <= last_day)
    )
    session.add_all([*signal_stats, *user_stats])
    await session.flush()
    return None


async def sum_signal_stats(session: AsyncSession, first_day: date, last_day: date) -> tuple[int, int, int, int]:
    """기간의 올라온 기사 수와 지금 연락, 지켜보기, 내려간 것 합"""
    lowered = (
        DailySignalStat.lowered_irrelevant_count
        + DailySignalStat.lowered_ordered_count
        + DailySignalStat.lowered_post_count
    )
    statement = select(
        func.coalesce(func.sum(DailySignalStat.collected_count), 0),
        func.coalesce(func.sum(DailySignalStat.now_count), 0),
        func.coalesce(func.sum(DailySignalStat.watch_count), 0),
        func.coalesce(func.sum(lowered), 0),
    ).where(DailySignalStat.stat_date >= first_day, DailySignalStat.stat_date <= last_day)
    collected, now, watch, lowered_sum = (await session.execute(statement)).one()
    return int(collected), int(now), int(watch), int(lowered_sum)


async def sum_user_stats(session: AsyncSession, first_day: date, last_day: date) -> tuple[int, int, int, int]:
    """기간의 담당 지정, 종결, 수주 건수와 계약 금액 합"""
    statement = select(
        func.coalesce(func.sum(DailyUserStat.claimed_count), 0),
        func.coalesce(func.sum(DailyUserStat.closed_count), 0),
        func.coalesce(func.sum(DailyUserStat.won_count), 0),
        func.coalesce(func.sum(DailyUserStat.contract_amount_krw), 0),
    ).where(DailyUserStat.stat_date >= first_day, DailyUserStat.stat_date <= last_day)
    claimed, closed, won, amount = (await session.execute(statement)).one()
    return int(claimed), int(closed), int(won), int(amount)


async def get_stats_updated_at(session: AsyncSession) -> datetime | None:
    """일별 통계를 마지막으로 집계한 시각"""
    return await session.scalar(select(func.max(DailySignalStat.updated_at)))


async def count_open_inquiries(session: AsyncSession) -> int:
    """아직 처리하지 않은 문의 수"""
    statement = select(func.count()).select_from(Inquiry).where(Inquiry.status == InquiryStatus.OPEN)
    return await session.scalar(statement) or 0


def _deal_facts() -> Select[DealFact]:
    """영업 건과 집계에 쓰는 딸린 값 조회"""
    return (
        select(Deal, User.name, Signal, SignalAnalysis, SignalProcurement.first_notice_date, DealResult)
        .join(User, User.id == Deal.owner_id)
        .join(Signal, Signal.id == Deal.signal_id)
        .outerjoin(SignalAnalysis, SignalAnalysis.signal_id == Signal.id)
        .outerjoin(SignalProcurement, SignalProcurement.signal_id == Signal.id)
        .outerjoin(DealResult, DealResult.deal_id == Deal.id)
    )


async def list_deal_facts(session: AsyncSession) -> list[DealFact]:
    """모든 영업 건의 집계용 값"""
    return [(row[0], row[1], row[2], row[3], row[4], row[5]) for row in await session.execute(_deal_facts())]


async def list_owner_deal_facts(session: AsyncSession, owner_id: UUID, offset: int, limit: int) -> list[DealFact]:
    """한 담당자의 영업 건을 담당 지정 최신순으로 한 페이지"""
    statement = _deal_facts().where(Deal.owner_id == owner_id)
    statement = statement.order_by(Deal.created_at.desc(), Deal.id.desc()).offset(offset).limit(limit)
    return [(row[0], row[1], row[2], row[3], row[4], row[5]) for row in await session.execute(statement)]


async def count_owner_deals(session: AsyncSession, owner_id: UUID) -> int:
    """한 담당자가 맡은 영업 건 수"""
    return await session.scalar(select(func.count()).select_from(Deal).where(Deal.owner_id == owner_id)) or 0


async def list_stage_entries(session: AsyncSession, deal_ids: list[UUID]) -> list[tuple[UUID, DealStage, datetime]]:
    """영업 건들의 단계 진입 기록을 시간순으로"""
    statement = (
        select(DealStageHistory.deal_id, DealStageHistory.stage, DealStageHistory.entered_at)
        .where(DealStageHistory.deal_id.in_(deal_ids))
        .order_by(DealStageHistory.entered_at)
    )
    return [(deal_id, stage, entered_at) for deal_id, stage, entered_at in await session.execute(statement)]


async def sum_user_stats_by_user(session: AsyncSession, first_day: date, last_day: date) -> dict[UUID, tuple[int, int, int, int]]:
    """담당자별 기간의 담당 지정, 종결, 수주 건수와 계약 금액 합"""
    statement = (
        select(
            DailyUserStat.user_id,
            func.sum(DailyUserStat.claimed_count),
            func.sum(DailyUserStat.closed_count),
            func.sum(DailyUserStat.won_count),
            func.sum(DailyUserStat.contract_amount_krw),
        )
        .where(DailyUserStat.stat_date >= first_day, DailyUserStat.stat_date <= last_day)
        .group_by(DailyUserStat.user_id)
    )
    return {row[0]: (int(row[1]), int(row[2]), int(row[3]), int(row[4])) for row in await session.execute(statement)}


async def list_evals_confirmed(session: AsyncSession, first_day: date, last_day: date) -> list[SignalEval]:
    """결과 확정일이 기간 안에 드는 평가 데이터 행"""
    statement = select(SignalEval).where(SignalEval.confirmed_at >= first_day, SignalEval.confirmed_at <= last_day)
    return list(await session.scalars(statement))


async def list_recent_sim_evals(session: AsyncSession, limit: int) -> list[SimEval]:
    """최근 실행부터 유사도 평가 기록"""
    statement = select(SimEval).order_by(SimEval.evaluated_at.desc(), SimEval.id.desc()).limit(limit)
    return list(await session.scalars(statement))


async def list_failed_ingests(session: AsyncSession, limit: int) -> list[tuple[Signal, SignalIngest | None]]:
    """분석에 실패한 채 남은 기사와 적재 기록을 최근 순으로"""
    statement = (
        select(Signal, SignalIngest)
        .outerjoin(SignalIngest, SignalIngest.signal_id == Signal.id)
        .where(Signal.analysis_status == AnalysisStatus.FAILED)
        .order_by(Signal.updated_at.desc())
        .limit(limit)
    )
    return [(signal, ingest) for signal, ingest in await session.execute(statement)]


async def list_recent_ingests(session: AsyncSession, limit: int) -> list[tuple[Signal, SignalIngest]]:
    """성공한 적재를 최근 순으로"""
    statement = (
        select(Signal, SignalIngest)
        .join(SignalIngest, SignalIngest.signal_id == Signal.id)
        .where(SignalIngest.error_reason.is_(None))
        .order_by(SignalIngest.finished_at.desc())
        .limit(limit)
    )
    return [(signal, ingest) for signal, ingest in await session.execute(statement)]


async def get_ingest_stats(session: AsyncSession, since: datetime) -> tuple[int, float | None]:
    """그 시각 뒤 성공한 적재 건수와 평균 걸린 시간"""
    statement = select(func.count(), func.avg(SignalIngest.latency_ms)).where(
        SignalIngest.error_reason.is_(None), SignalIngest.finished_at >= since
    )
    count, average = (await session.execute(statement)).one()
    return count, float(average) if average is not None else None
