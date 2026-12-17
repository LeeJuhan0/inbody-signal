from datetime import date, datetime
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.admin.models import DailySignalStat, DailyUserStat
from app.deals.enums import DealStage
from app.deals.models import Deal, DealResult, DealStageHistory
from app.inquiries.enums import InquiryStatus
from app.inquiries.models import Inquiry
from app.signals.enums import AnalysisStatus
from app.signals.models import Signal, SignalRestore


def list_signals_created(session: Session, start: datetime, end: datetime) -> list[Signal]:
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
    return list(session.scalars(statement).unique())


def list_restore_times(session: Session, start: datetime, end: datetime) -> list[datetime]:
    """기간에 무관을 되돌린 시각"""
    statement = select(SignalRestore.created_at).where(SignalRestore.created_at >= start, SignalRestore.created_at < end)
    return list(session.scalars(statement))


def list_inquiry_times(session: Session, start: datetime, end: datetime) -> list[datetime]:
    """기간에 들어온 문의의 작성 시각"""
    statement = select(Inquiry.created_at).where(Inquiry.created_at >= start, Inquiry.created_at < end)
    return list(session.scalars(statement))


def list_claims(session: Session, start: datetime, end: datetime) -> list[tuple[UUID, datetime]]:
    """기간에 담당 지정한 사람과 시각"""
    statement = select(Deal.owner_id, Deal.created_at).where(Deal.created_at >= start, Deal.created_at < end)
    return [(owner_id, created_at) for owner_id, created_at in session.execute(statement)]


def list_stage_changes(session: Session, start: datetime, end: datetime) -> list[tuple[UUID, datetime]]:
    """기간에 단계를 바꾼 사람과 시각, 담당 지정 제외"""
    statement = select(DealStageHistory.changed_by_id, DealStageHistory.entered_at).where(
        DealStageHistory.entered_at >= start,
        DealStageHistory.entered_at < end,
        DealStageHistory.stage != DealStage.ASSIGNED,
    )
    return [(user_id, entered_at) for user_id, entered_at in session.execute(statement)]


def list_closings(session: Session, start: datetime, end: datetime) -> list[tuple[UUID, datetime, bool, int | None]]:
    """기간에 처음 기록된 결과의 담당자, 시각, 수주 여부, 금액"""
    statement = (
        select(Deal.owner_id, DealResult.created_at, DealResult.inbody_won, DealResult.contract_amount_krw)
        .join(Deal, Deal.id == DealResult.deal_id)
        .where(DealResult.created_at >= start, DealResult.created_at < end)
    )
    return [(owner_id, created_at, won, amount) for owner_id, created_at, won, amount in session.execute(statement)]


def replace_stats(
    session: Session,
    first_day: date,
    last_day: date,
    signal_stats: list[DailySignalStat],
    user_stats: list[DailyUserStat],
) -> None:
    """기간의 일별 통계를 지우고 새로 넣기"""
    session.execute(
        delete(DailySignalStat).where(DailySignalStat.stat_date >= first_day, DailySignalStat.stat_date <= last_day)
    )
    session.execute(
        delete(DailyUserStat).where(DailyUserStat.stat_date >= first_day, DailyUserStat.stat_date <= last_day)
    )
    session.add_all([*signal_stats, *user_stats])
    session.flush()
    return None


def sum_signal_stats(session: Session, first_day: date, last_day: date) -> tuple[int, int, int, int]:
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
    collected, now, watch, lowered_sum = session.execute(statement).one()
    return int(collected), int(now), int(watch), int(lowered_sum)


def sum_user_stats(session: Session, first_day: date, last_day: date) -> tuple[int, int, int, int]:
    """기간의 담당 지정, 종결, 수주 건수와 계약 금액 합"""
    statement = select(
        func.coalesce(func.sum(DailyUserStat.claimed_count), 0),
        func.coalesce(func.sum(DailyUserStat.closed_count), 0),
        func.coalesce(func.sum(DailyUserStat.won_count), 0),
        func.coalesce(func.sum(DailyUserStat.contract_amount_krw), 0),
    ).where(DailyUserStat.stat_date >= first_day, DailyUserStat.stat_date <= last_day)
    claimed, closed, won, amount = session.execute(statement).one()
    return int(claimed), int(closed), int(won), int(amount)


def get_stats_updated_at(session: Session) -> datetime | None:
    """일별 통계를 마지막으로 집계한 시각"""
    return session.scalar(select(func.max(DailySignalStat.updated_at)))


def count_open_inquiries(session: Session) -> int:
    """아직 처리하지 않은 문의 수"""
    statement = select(func.count()).select_from(Inquiry).where(Inquiry.status == InquiryStatus.OPEN)
    return session.scalar(statement) or 0
