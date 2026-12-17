from collections.abc import Mapping
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.bids import repository
from app.bids.models import BidNotice


def import_research_notices(session: Session, rows: list[Mapping[str, Any]]) -> int:
    """연구용 입찰공고에서 아직 없는 공고만 가져오기"""
    known_nos = repository.list_notice_nos(session)
    notices = [
        BidNotice(
            bid_notice_no=row["bid_notice_no"],
            notice_date=date.fromisoformat(row["notice_date"]),
            title=row["title"],
            notice_org=row["notice_org"],
            demand_org=row["demand_org"],
            product_name=row["product_name"],
            budget_krw=row["budget_krw"],
            kind=row["kind"],
        )
        for row in rows
        if row["bid_notice_no"] not in known_nos
    ]
    repository.save_notices(session, notices)
    return len(notices)
