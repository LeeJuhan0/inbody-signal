from collections import Counter
from datetime import date
from uuid import UUID

from app.bids import repository as bids_repository
from app.bids.enums import ProcurementStatus
from app.bids.models import BidNotice
from app.clients import postgres
from app.core import clock
from app.core.config import get_settings
from app.core.schemas import PageOut
from app.signals import repository, utils
from app.signals.enums import Tier
from app.signals.models import Signal, SignalMark, TierJudgment
from app.signals.schemas import (
    ChunksOut,
    FeedData,
    MarksOut,
    OwnerOut,
    ProcurementOut,
    SignalCardOut,
    TierCountsOut,
)


def list_feed(user_id: UUID, tier: Tier, facility_type: str | None, page: int, size: int) -> FeedData:
    """탭별 건수와 요청한 탭의 카드 한 페이지"""
    today = clock.today_kst()
    now_window_months = get_settings().now_window_months
    with postgres.transaction() as session:
        signals = repository.list_analyzed_signals(session, facility_type)
        judged = [(signal, signal.judge_tier(today, now_window_months)) for signal in signals]
        counts = Counter(judgment.tier for _, judgment in judged)
        in_tab = sorted(
            (pair for pair in judged if pair[1].tier == tier),
            key=lambda pair: utils.feed_sort_key(_open_date(pair[0]), pair[0].published_at, pair[0].id),
        )
        on_page = in_tab[(page - 1) * size : page * size]

        signal_ids = [signal.id for signal, _ in on_page]
        comment_counts = repository.count_comments(session, signal_ids)
        marks = {mark.signal_id: mark for mark in repository.list_marks(session, user_id, signal_ids)}
        chunk_texts = {(chunk.signal_id, chunk.slot): chunk.text for chunk in repository.list_chunks(session, signal_ids)}
        notice_nos = [
            signal.procurement.first_bid_notice_no
            for signal, _ in on_page
            if signal.procurement and signal.procurement.first_bid_notice_no
        ]
        notices = {notice.bid_notice_no: notice for notice in bids_repository.list_notices(session, notice_nos)}

        items = [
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
                days_until_open=_days_until(_open_date(signal), today),
                chunks=_chunks_out(signal.id, chunk_texts),
                procurement=_procurement_out(signal, notices),
                owner=OwnerOut(user_id=signal.deal.owner_id, name=signal.deal.owner.name) if signal.deal else None,
                comment_count=comment_counts.get(signal.id, 0),
                my_marks=_marks_out(marks.get(signal.id)),
                article_url=signal.article_url,
            )
            for signal, judgment in on_page
        ]
        return FeedData(
            counts=TierCountsOut(now=counts[Tier.NOW], watch=counts[Tier.WATCH], lowered=counts[Tier.LOWERED]),
            items=items,
            page=PageOut(
                page=page, size=size, total_items=len(in_tab), total_pages=utils.total_pages(len(in_tab), size)
            ),
        )


def _open_date(signal: Signal) -> date | None:
    """분석이 읽은 예상 개소일"""
    return signal.analysis.expected_open_date if signal.analysis else None


def _days_until(open_date: date | None, today: date) -> int | None:
    """오늘부터 예상 개소일까지 남은 날"""
    return (open_date - today).days if open_date else None


def _chunks_out(signal_id: UUID, chunk_texts: dict[tuple[UUID | None, str], str]) -> ChunksOut:
    """기사 한 건의 칸별 청크 문장"""
    return ChunksOut(
        budget_amount=chunk_texts.get((signal_id, "budget_amount")),
        budget_stage=chunk_texts.get((signal_id, "budget_stage")),
        need=chunk_texts.get((signal_id, "need")),
        timeline=chunk_texts.get((signal_id, "timeline")),
        summary=chunk_texts.get((signal_id, "summary")),
    )


def _procurement_out(signal: Signal, notices: dict[str, BidNotice]) -> ProcurementOut:
    """조달 대조 요약, 없으면 미확인"""
    procurement = signal.procurement
    if procurement is None:
        return ProcurementOut(
            status=ProcurementStatus.NOT_FOUND, first_notice_date=None, notice_title=None, org_notice_count=0
        )
    notice = notices.get(procurement.first_bid_notice_no or "")
    return ProcurementOut(
        status=procurement.status,
        first_notice_date=procurement.first_notice_date,
        notice_title=notice.title if notice else None,
        org_notice_count=procurement.org_notice_count,
    )


def _marks_out(mark: SignalMark | None) -> MarksOut:
    """내 표시, 없으면 둘 다 꺼짐"""
    return MarksOut(liked=mark.liked if mark else False, saved=mark.saved if mark else False)
