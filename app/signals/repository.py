from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.bids.models import BidNotice
from app.deals.models import Deal
from app.signals.enums import AnalysisStatus
from app.signals.models import Comment, Signal, SignalAnalysis, SignalChunk, SignalEval, SignalMark


def list_analyzed_signals(session: Session, facility_type: str | None) -> list[Signal]:
    """분석이 끝난 기사와 판정용 관계 조회"""
    statement = (
        select(Signal)
        .where(Signal.analysis_status == AnalysisStatus.DONE)
        .options(
            joinedload(Signal.analysis),
            joinedload(Signal.restore),
            joinedload(Signal.procurement),
            joinedload(Signal.deal).joinedload(Deal.owner),
        )
    )
    if facility_type is not None:
        statement = statement.where(Signal.analysis.has(SignalAnalysis.facility_type == facility_type))
    return list(session.scalars(statement).unique())


def count_comments(session: Session, signal_ids: list[UUID]) -> dict[UUID, int]:
    """기사별 댓글 수"""
    statement = select(Comment.signal_id, func.count()).where(Comment.signal_id.in_(signal_ids)).group_by(Comment.signal_id)
    return {signal_id: count for signal_id, count in session.execute(statement)}


def list_marks(session: Session, user_id: UUID, signal_ids: list[UUID]) -> list[SignalMark]:
    """한 사용자가 기사들에 남긴 표시"""
    statement = select(SignalMark).where(SignalMark.user_id == user_id, SignalMark.signal_id.in_(signal_ids))
    return list(session.scalars(statement))


def list_chunks(session: Session, signal_ids: list[UUID]) -> list[SignalChunk]:
    """기사들의 청크 문장"""
    statement = select(SignalChunk).where(SignalChunk.signal_id.in_(signal_ids))
    return list(session.scalars(statement))


def list_price_ranges(session: Session, facility_types: list[str]) -> dict[str, tuple[int, int, int]]:
    """시설 유형별 과거 공고 예산 최소 최대 건수"""
    statement = (
        select(SignalEval.facility_type, func.min(BidNotice.budget_krw), func.max(BidNotice.budget_krw), func.count())
        .join(BidNotice, BidNotice.bid_notice_no == SignalEval.bid_notice_no)
        .where(SignalEval.facility_type.in_(facility_types), BidNotice.budget_krw.is_not(None))
        .group_by(SignalEval.facility_type)
    )
    return {facility_type: (low, high, count) for facility_type, low, high, count in session.execute(statement)}
