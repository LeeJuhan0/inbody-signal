from datetime import date, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, joinedload

from app.admin.models import DailySignalStat, DailyUserStat
from app.cases.models import SignalEval, SimEval
from app.deals.enums import DealStage
from app.deals.models import Deal, DealResult, DealStageHistory
from app.inquiries.enums import InquiryStatus
from app.inquiries.models import Inquiry
from app.feed.enums import AnalysisStatus
from app.feed.models import Signal, SignalClusterEdit, SignalIngest, SignalRestore


async def list_signals_created(session: AsyncSession, start: datetime, end: datetime) -> list[Signal]:
    """기간에 올라온 분석 끝난 기사와 하위 값"""
    statement = (
        select(Signal)
        .where(Signal.analysis_status == AnalysisStatus.DONE, Signal.created_at >= start, Signal.created_at < end)
        .options(
            joinedload(Signal.analysis),
            joinedload(Signal.restore),
        )
    )
    return list((await session.scalars(statement)).unique())


async def list_restores(session: AsyncSession, start: datetime, end: datetime) -> list[SignalRestore]:
    """기간에 무관을 되돌린 기록"""
    statement = select(SignalRestore).where(SignalRestore.created_at >= start, SignalRestore.created_at < end)
    return list(await session.scalars(statement))


async def list_cluster_edits(session: AsyncSession, start: datetime, end: datetime) -> list[SignalClusterEdit]:
    """기간에 기사가 묶이거나 빠진 기록"""
    statement = select(SignalClusterEdit).where(SignalClusterEdit.created_at >= start, SignalClusterEdit.created_at < end)
    return list(await session.scalars(statement))


async def list_inquiries_created(session: AsyncSession, start: datetime, end: datetime) -> list[Inquiry]:
    """기간에 들어온 문의"""
    return list(await session.scalars(select(Inquiry).where(Inquiry.created_at >= start, Inquiry.created_at < end)))


async def list_deals_claimed(session: AsyncSession, start: datetime, end: datetime) -> list[Deal]:
    """기간에 담당 지정된 영업 건"""
    return list(await session.scalars(select(Deal).where(Deal.created_at >= start, Deal.created_at < end)))


async def list_stage_changes(session: AsyncSession, start: datetime, end: datetime) -> list[DealStageHistory]:
    """기간의 단계 변경 기록, 담당 지정 제외"""
    statement = select(DealStageHistory).where(
        DealStageHistory.entered_at >= start,
        DealStageHistory.entered_at < end,
        DealStageHistory.stage != DealStage.ASSIGNED,
    )
    return list(await session.scalars(statement))


async def list_deals_closed(session: AsyncSession, start: datetime, end: datetime) -> list[Deal]:
    """기간에 결과가 처음 기록된 영업 건과 결과"""
    statement = (
        select(Deal)
        .join(Deal.result)
        .where(DealResult.created_at >= start, DealResult.created_at < end)
        .options(contains_eager(Deal.result))
    )
    return list(await session.scalars(statement))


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


async def list_signal_stats(session: AsyncSession, first_day: date, last_day: date) -> list[DailySignalStat]:
    """기간의 일별 기사 통계"""
    statement = select(DailySignalStat).where(DailySignalStat.stat_date >= first_day, DailySignalStat.stat_date <= last_day)
    return list(await session.scalars(statement))


async def list_user_stats(session: AsyncSession, first_day: date, last_day: date) -> list[DailyUserStat]:
    """기간의 일별 담당자 통계"""
    statement = select(DailyUserStat).where(DailyUserStat.stat_date >= first_day, DailyUserStat.stat_date <= last_day)
    return list(await session.scalars(statement))


async def find_latest_signal_stat(session: AsyncSession) -> DailySignalStat | None:
    """가장 마지막에 집계된 일별 기사 통계"""
    statement = select(DailySignalStat).order_by(DailySignalStat.updated_at.desc().nulls_last()).limit(1)
    return (await session.scalars(statement)).one_or_none()


async def count_open_inquiries(session: AsyncSession) -> int:
    """아직 처리하지 않은 문의 수"""
    statement = select(func.count()).select_from(Inquiry).where(Inquiry.status == InquiryStatus.OPEN)
    return await session.scalar(statement) or 0


async def list_all_deals(session: AsyncSession) -> list[Deal]:
    """모든 영업 건과 결과를 담당 지정 순으로"""
    statement = select(Deal).options(joinedload(Deal.result)).order_by(Deal.created_at, Deal.id)
    return list(await session.scalars(statement))


async def list_owner_deals(session: AsyncSession, owner_id: UUID, offset: int, limit: int) -> list[Deal]:
    """한 담당자의 영업 건과 결과를 담당 지정 최신순으로 한 페이지"""
    statement = select(Deal).where(Deal.owner_id == owner_id).options(joinedload(Deal.result))
    statement = statement.order_by(Deal.created_at.desc(), Deal.id.desc()).offset(offset).limit(limit)
    return list(await session.scalars(statement))


async def count_owner_deals(session: AsyncSession, owner_id: UUID) -> int:
    """한 담당자가 맡은 영업 건 수"""
    return await session.scalar(select(func.count()).select_from(Deal).where(Deal.owner_id == owner_id)) or 0


async def list_stage_entries(session: AsyncSession, deal_ids: list[UUID]) -> list[DealStageHistory]:
    """영업 건들의 단계 진입 기록을 시간순으로"""
    statement = select(DealStageHistory).where(DealStageHistory.deal_id.in_(deal_ids)).order_by(DealStageHistory.entered_at)
    return list(await session.scalars(statement))


async def list_evals_confirmed(session: AsyncSession, first_day: date, last_day: date) -> list[SignalEval]:
    """결과 확정일이 기간 안에 드는 평가 데이터 행"""
    statement = select(SignalEval).where(SignalEval.confirmed_at >= first_day, SignalEval.confirmed_at <= last_day)
    return list(await session.scalars(statement))


async def list_recent_sim_evals(session: AsyncSession, limit: int) -> list[SimEval]:
    """최근 실행부터 유사도 평가 기록"""
    statement = select(SimEval).order_by(SimEval.evaluated_at.desc(), SimEval.id.desc()).limit(limit)
    return list(await session.scalars(statement))


async def list_failed_signals(session: AsyncSession, limit: int) -> list[Signal]:
    """분석에 실패한 채 남은 기사를 최근 순으로"""
    statement = select(Signal).where(Signal.analysis_status == AnalysisStatus.FAILED)
    return list(await session.scalars(statement.order_by(Signal.updated_at.desc()).limit(limit)))


async def list_ingests(session: AsyncSession, signal_ids: list[UUID]) -> list[SignalIngest]:
    """기사들의 적재 기록"""
    return list(await session.scalars(select(SignalIngest).where(SignalIngest.signal_id.in_(signal_ids))))


async def list_recent_ingests(session: AsyncSession, limit: int) -> list[SignalIngest]:
    """성공한 적재 기록을 최근 순으로"""
    statement = select(SignalIngest).where(SignalIngest.error_reason.is_(None))
    return list(await session.scalars(statement.order_by(SignalIngest.finished_at.desc()).limit(limit)))


async def list_ingests_since(session: AsyncSession, since: datetime) -> list[SignalIngest]:
    """그 시각 뒤 성공한 적재 기록"""
    statement = select(SignalIngest).where(SignalIngest.error_reason.is_(None), SignalIngest.finished_at >= since)
    return list(await session.scalars(statement))
