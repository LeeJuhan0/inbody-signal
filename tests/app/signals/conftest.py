from collections.abc import Callable
from datetime import date, timedelta
from uuid import UUID

import pytest

from app.bids.enums import ProcurementStatus
from app.bids.models import BidNotice, SignalProcurement
from app.clients import postgres
from app.core import clock, ids
from app.deals.models import Deal
from app.signals.enums import AnalysisStatus, TopicType
from app.signals.models import Comment, Signal, SignalAnalysis, SignalChunk, SignalMark


@pytest.fixture
def make_signal() -> Callable[..., UUID]:
    """분석까지 끝난 기사를 저장하는 함수"""

    def _make(
        title: str = "치유의 숲 조성",
        topic_type: TopicType = TopicType.PLANNING,
        days_until_open: int | None = 30,
        published_days_ago: int = 1,
        facility_type: str = "healingForest",
        analysis_status: AnalysisStatus = AnalysisStatus.DONE,
        ordered_notice_title: str | None = None,
        owner_id: UUID | None = None,
        comment_author_ids: tuple[UUID, ...] = (),
        saved_by_id: UUID | None = None,
        chunks: dict[str, str] | None = None,
        organization_id: UUID | None = None,
        article_dept_name: str | None = None,
    ) -> UUID:
        """기사와 딸린 행 저장"""
        today = clock.today_kst()
        signal_id = ids.new_id()
        open_date = today + timedelta(days=days_until_open) if days_until_open is not None else None
        with postgres.transaction() as session:
            session.add(
                Signal(
                    id=signal_id,
                    article_url=f"https://news.example.com/{signal_id}",
                    title=title,
                    publisher="예시일보",
                    published_at=today - timedelta(days=published_days_ago),
                    analysis_status=analysis_status,
                )
            )
            session.flush()
            session.add(
                SignalAnalysis(
                    signal_id=signal_id,
                    org_name="예시시",
                    facility_type=facility_type,
                    topic_type=topic_type,
                    expected_open_date=open_date,
                    expected_open_text="오는 8월 준공" if open_date else None,
                    budget_stage=1,
                    budget_amount_krw=None,
                    organization_id=organization_id,
                    dept_name=article_dept_name,
                    dept_evidence="산림과가 사업을 맡는다." if article_dept_name else None,
                )
            )
            if ordered_notice_title is not None:
                notice_no = f"R26BK{signal_id.hex[-10:]}"
                session.add(
                    BidNotice(
                        bid_notice_no=notice_no,
                        notice_date=date(2026, 5, 2),
                        title=ordered_notice_title,
                        notice_url=f"https://g2b.example.com/{notice_no}",
                    )
                )
                session.flush()
                session.add(
                    SignalProcurement(
                        signal_id=signal_id,
                        status=ProcurementStatus.ALREADY_ORDERED,
                        first_notice_date=date(2026, 5, 2),
                        first_bid_notice_no=notice_no,
                        org_notice_count=3,
                    )
                )
            if owner_id is not None:
                session.add(Deal(signal_id=signal_id, owner_id=owner_id, stage_changed_at=clock.now_utc()))
            for author_id in comment_author_ids:
                session.add(Comment(signal_id=signal_id, author_id=author_id, content="확인했습니다"))
            if saved_by_id is not None:
                session.add(SignalMark(signal_id=signal_id, user_id=saved_by_id, saved=True))
            for slot, text in (chunks or {}).items():
                session.add(SignalChunk(signal_id=signal_id, slot=slot, text=text))
        return signal_id

    return _make
