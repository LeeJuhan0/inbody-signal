from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bids.models import BidNotice


async def list_notices(session: AsyncSession, bid_notice_nos: list[str]) -> list[BidNotice]:
    """공고번호 목록으로 입찰공고 조회"""
    if not bid_notice_nos:
        return []
    statement = select(BidNotice).where(BidNotice.bid_notice_no.in_(bid_notice_nos))
    return list(await session.scalars(statement))


async def list_notice_nos(session: AsyncSession) -> set[str]:
    """이미 저장된 공고번호"""
    return set(await session.scalars(select(BidNotice.bid_notice_no)))


async def save_notices(session: AsyncSession, notices: list[BidNotice]) -> None:
    """입찰공고 여러 건 저장"""
    session.add_all(notices)
    await session.flush()
    return None
