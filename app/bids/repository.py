from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.bids.enums import BidTiming, ProcurementStatus
from app.bids.models import BidMatch, BidNotice, SignalProcurement


async def list_notices(session: AsyncSession, bid_notice_nos: list[str]) -> list[BidNotice]:
    """공고번호 목록으로 입찰공고 조회"""
    if not bid_notice_nos:
        return []

    statement = select(BidNotice).where(BidNotice.bid_notice_no.in_(bid_notice_nos))
    return list(await session.scalars(statement))


async def save_notices(session: AsyncSession, notices: list[BidNotice]) -> None:
    """입찰공고 여러 건 저장"""
    session.add_all(notices)
    await session.flush()
    return None


async def save_new_notices(session: AsyncSession, rows: list[dict[str, Any]]) -> int:
    """이미 있는 공고번호는 건너뛰고 저장한 건수"""
    if not rows:
        return 0

    statement = insert(BidNotice).values(rows).on_conflict_do_nothing(index_elements=["bid_notice_no"])
    return len((await session.scalars(statement.returning(BidNotice.bid_notice_no))).all())


async def list_all_notices(session: AsyncSession) -> list[BidNotice]:
    """저장된 입찰공고 전부를 공고번호 순으로"""
    return list(await session.scalars(select(BidNotice).order_by(BidNotice.bid_notice_no)))


async def replace_matches(
    session: AsyncSession,
    signal_id: UUID,
    matches: list[tuple[str, date, BidTiming, str]],
    summary: tuple[ProcurementStatus, date | None, str | None],
) -> None:
    """기사의 대조 원장과 요약을 새로 저장"""
    await session.execute(delete(BidMatch).where(BidMatch.signal_id == signal_id))
    session.add_all(
        BidMatch(signal_id=signal_id, bid_notice_no=no, timing=timing, same_facility=bool(evidence), matched_on=evidence)
        for no, _, timing, evidence in matches
    )
    status, first_notice_date, first_bid_notice_no = summary
    values = {
        "status": status,
        "first_notice_date": first_notice_date,
        "first_bid_notice_no": first_bid_notice_no,
        "org_notice_count": len(matches),
    }
    statement = insert(SignalProcurement).values(signal_id=signal_id, **values)
    await session.execute(statement.on_conflict_do_update(index_elements=["signal_id"], set_=values))
    await session.flush()
    return None


async def list_procurements(session: AsyncSession, signal_ids: list[UUID]) -> list[SignalProcurement]:
    """기사들의 조달 대조 요약"""
    return list(await session.scalars(select(SignalProcurement).where(SignalProcurement.signal_id.in_(signal_ids))))
