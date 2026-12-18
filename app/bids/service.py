import asyncio
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.bids import repository, utils
from app.bids.models import BidNotice
from app.bids.schemas import NoticeOut, ProcurementOut
from app.clients import g2b
from app.core.schemas import ItemsData
from app.organizations import repository as organizations_repository


async def import_research_notices(session: AsyncSession, rows: list[Mapping[str, Any]]) -> int:
    """연구용 입찰공고에서 아직 없는 공고만 가져오기"""
    known_nos = await _known_nos(session, rows)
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
    await repository.save_notices(session, notices)
    return len(notices)


async def _known_nos(session: AsyncSession, rows: Sequence[Mapping[str, Any]]) -> set[str]:
    """받은 공고 가운데 이미 저장된 공고번호"""
    notices = await repository.list_notices(session, [row["bid_notice_no"] for row in rows])
    return {notice.bid_notice_no for notice in notices}


async def fetch_notices(start: date, end: date) -> list[dict[str, Any]]:
    """나라장터에서 기간 안의 입찰공고 받기"""
    return await g2b.list_notices(start, end)


async def save_notices(session: AsyncSession, rows: list[dict[str, Any]]) -> int:
    """받은 공고를 기관에 묶어 저장한 건수"""
    known_nos = await _known_nos(session, rows)
    new_rows = [row for row in rows if row["bid_notice_no"] not in known_nos]
    for row in new_rows:
        org_name = row["demand_org"] or row["notice_org"]
        row["demand_organization_id"] = (
            (await organizations_repository.get_or_create_organization(session, org_name)).id if org_name else None
        )
    return await repository.save_new_notices(session, new_rows)


async def match_signals(session: AsyncSession, signals: list[tuple[UUID, str | None, str | None, str, date]]) -> int:
    """받은 기사들을 수집해 둔 공고와 대조"""
    notices = [
        (notice.bid_notice_no, notice.notice_date, notice.title, notice.demand_org, notice.notice_org)
        for notice in await repository.list_all_notices(session)
    ]
    results = await asyncio.to_thread(_match_all, signals, notices)
    for matched_id, matches in results:
        await repository.replace_matches(session, matched_id, matches, utils.summarize(matches))
    return len(results)


def _match_all(
    signals: list[tuple[UUID, str | None, str | None, str, date]],
    notices: list[tuple[str, date, str, str | None, str | None]],
) -> list[tuple[UUID, list[tuple[str, date, Any, str]]]]:
    """기사마다 기관이 같은 공고 찾기"""
    return [
        (signal_id, utils.match_notices(org_name, facility_type, title, published_at, notices))
        for signal_id, org_name, facility_type, title, published_at in signals
    ]


async def list_procurements(session: AsyncSession, signal_ids: list[UUID]) -> ItemsData[ProcurementOut]:
    """조달 대조가 있는 기사의 대조 요약"""
    procurements = await repository.list_procurements(session, signal_ids)
    first_nos = [procurement.first_bid_notice_no for procurement in procurements if procurement.first_bid_notice_no]
    notices = {notice.bid_notice_no: notice for notice in await repository.list_notices(session, first_nos)}
    return ItemsData.of(
        [ProcurementOut.of(procurement, notices.get(procurement.first_bid_notice_no)) for procurement in procurements]
    )


async def list_notices(session: AsyncSession, notice_nos: list[str]) -> ItemsData[NoticeOut]:
    """공고 번호로 찾은 공고의 이름과 주소"""
    return ItemsData.of([NoticeOut.of(notice) for notice in await repository.list_notices(session, notice_nos)])
