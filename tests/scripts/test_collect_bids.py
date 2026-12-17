import asyncio
import sys
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import func, select

from app.bids.enums import ProcurementStatus
from app.bids.models import BidMatch, BidNotice, SignalProcurement
from app.clients import g2b
from app.core import clock, ids
from app.organizations.models import Organization
from app.signals.enums import AnalysisStatus
from app.signals.models import Signal, SignalAnalysis
from scripts import collect_bids
from tests import database


def _notice(no: str, days_ago: int, title: str, demand_org: str) -> dict[str, Any]:
    """나라장터 클라이언트가 돌려주는 공고 칸 값"""
    return {
        "bid_notice_no": no,
        "notice_date": clock.today_kst() - timedelta(days=days_ago),
        "title": title,
        "notice_org": demand_org,
        "demand_org": demand_org,
        "product_name": "체지방측정기",
        "budget_krw": 47_000_000,
        "kind": "등록공고",
        "official_name": None,
        "official_phone": None,
        "notice_url": f"https://www.g2b.go.kr/{no}",
    }


def _run(monkeypatch: pytest.MonkeyPatch, notices: list[dict[str, Any]], *arguments: str) -> list[tuple[date, date]]:
    """나라장터를 가짜로 바꾸고 수집 스크립트 실행, 조회한 기간 반환"""
    periods: list[tuple[date, date]] = []

    async def _list_notices(start: date, end: date) -> list[dict[str, Any]]:
        """조회 기간을 적어 두고 정해 둔 공고 반환"""
        periods.append((start, end))
        return [dict(notice) for notice in notices]

    monkeypatch.setattr(g2b, "list_notices", _list_notices)
    monkeypatch.setattr(sys, "argv", ["collect_bids", *arguments])
    asyncio.run(collect_bids.main())
    return periods


def _make_signal(title: str, org_name: str) -> UUID:
    """어제 발행된 분석 끝난 기사 저장"""
    signal_id = ids.new_id()
    with database.transaction() as session:
        session.add(
            Signal(
                id=signal_id,
                article_url=f"https://news.example.com/{signal_id}",
                title=title,
                published_at=clock.today_kst() - timedelta(days=1),
                analysis_status=AnalysisStatus.DONE,
            )
        )
        session.flush()
        session.add(SignalAnalysis(signal_id=signal_id, org_name=org_name, facility_type="healingForest"))
    return signal_id


def test_최근_7일_공고를_저장하고_발행일_이전_공고가_있는_기사는_내려간다(
    monkeypatch: pytest.MonkeyPatch,
):
    ordered_id = _make_signal("횡성 치유의 숲 조성", "강원특별자치도 횡성군")
    other_id = _make_signal("평창 치유의 숲 조성", "강원특별자치도 평창군")
    notices = [_notice("R26BK00000001-000", 3, "횡성 치유의 숲 체성분분석기 구입", "강원특별자치도 횡성군")]

    periods = _run(monkeypatch, notices)

    today = clock.today_kst()
    assert periods == [(today - timedelta(days=6), today)]
    with database.transaction() as session:
        summaries = {row.signal_id: row for row in session.scalars(select(SignalProcurement))}
        match = session.scalars(select(BidMatch)).one()
        notice = session.scalars(select(BidNotice)).one()
        organization = session.scalars(select(Organization)).one()
    assert (summaries[ordered_id].status, summaries[ordered_id].first_bid_notice_no) == (
        ProcurementStatus.ALREADY_ORDERED,
        "R26BK00000001-000",
    )
    assert (summaries[other_id].status, summaries[other_id].org_notice_count) == (ProcurementStatus.NOT_FOUND, 0)
    assert (match.signal_id, match.same_facility, match.matched_on) == (ordered_id, True, "치유의 숲")
    assert (notice.demand_organization_id, organization.name) == (organization.id, "강원특별자치도 횡성군")


def test_다시_돌려도_공고와_대조_행이_늘지_않고_since로_기간을_넓힌다(
    monkeypatch: pytest.MonkeyPatch,
):
    _make_signal("횡성 치유의 숲 조성", "강원특별자치도 횡성군")
    notices = [_notice("R26BK00000001-000", 3, "횡성 치유의 숲 체성분분석기 구입", "강원특별자치도 횡성군")]

    _run(monkeypatch, notices)
    periods = _run(monkeypatch, notices, "--since", "2026-01-01")

    assert periods == [(date(2026, 1, 1), clock.today_kst())]
    with database.transaction() as session:
        counts = [session.scalar(select(func.count()).select_from(model)) for model in (BidNotice, BidMatch, SignalProcurement)]
    assert counts == [1, 1, 1]
