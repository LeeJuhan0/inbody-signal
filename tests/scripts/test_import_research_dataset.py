import asyncio
import sys

import pytest
from sqlalchemy import func, select

from app.bids.models import BidNotice
from app.signals.enums import EvalLabel, LabelSource, NegReason
from app.signals import service as signals_service
from app.signals.models import SignalChunk, SignalEval
from scripts import import_research_dataset
from tests import database


def _run(monkeypatch: pytest.MonkeyPatch) -> None:
    """인자 없이 저장소의 연구 데이터로 실행"""
    monkeypatch.setattr(sys, "argv", ["import_research_dataset"])
    asyncio.run(import_research_dataset.main())


def test_연구_데이터_79건과_청크와_공고를_옮기고_다시_돌려도_늘지_않는다(monkeypatch: pytest.MonkeyPatch):
    _run(monkeypatch)
    _run(monkeypatch)

    with database.transaction() as session:
        rows = list(session.scalars(select(SignalEval)))
        labels = {label: sum(row.label == label for row in rows) for label in EvalLabel}
        post_opening = sum(row.neg_reason == NegReason.POST_OPENING for row in rows)
        embedded = session.scalar(select(func.count()).where(SignalChunk.embedding.is_not(None)))
        assert len(rows) == 79
        assert labels == {EvalLabel.POSITIVE: 23, EvalLabel.NEGATIVE: 36, EvalLabel.IRRELEVANT: 20}
        assert post_opening == 24
        assert all(row.publisher and row.label_source == LabelSource.G2B_VERIFIED for row in rows)
        assert all(row.body is None and row.signal_id is None for row in rows)
        assert {row.facility_type for row in rows} >= {"healingForest", "fitnessCertCenter", "other"}
        assert session.scalar(select(func.count()).select_from(SignalChunk)) == 338
        assert embedded is not None and embedded > 300
        assert session.scalar(select(func.count()).select_from(BidNotice)) == 374


def test_옮긴_사례는_사례_상세에서_매체가_보인다(monkeypatch: pytest.MonkeyPatch):
    _run(monkeypatch)
    with database.transaction() as session:
        case_id = session.scalars(select(SignalEval.id).where(SignalEval.bid_notice_no == "R25BK00843097-000")).one()
    data = database.call(signals_service.get_case, case_id).model_dump(mode="json", by_alias=True)

    assert (data["publisher"], data["outcome"], data["body"]) == ("쿠키뉴스", "ordered", None)
    assert data["result"]["winnerType"] == "inbody"
    assert data["result"]["noticeDate"] == "2025-05-13"
