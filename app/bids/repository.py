from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bids.models import BidNotice


def list_notices(session: Session, bid_notice_nos: list[str]) -> list[BidNotice]:
    """공고번호 목록으로 입찰공고 조회"""
    if not bid_notice_nos:
        return []
    statement = select(BidNotice).where(BidNotice.bid_notice_no.in_(bid_notice_nos))
    return list(session.scalars(statement))
