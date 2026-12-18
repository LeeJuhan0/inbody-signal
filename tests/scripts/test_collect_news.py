import asyncio
import sys
from typing import Any

import pytest
from sqlalchemy import select

from app.clients import article, bedrock, naver
from app.signals import utils
from app.signals.enums import AnalysisStatus
from app.signals.models import Signal
from scripts import collect_news
from tests import database

_BODY = "횡성군은 청태산 일대에 치유의 숲을 조성한다고 밝혔다. " * 10
_EXTRACTION = {
    "topic_type": "planning",
    "org_name": "강원특별자치도 횡성군",
    "facility_type": "healingForest",
    "evidence_sentence": None,
    "keywords": ["치유의 숲"],
    "budget_amount_sentence": None,
    "budget_stage_sentence": None,
    "need_sentence": None,
    "timeline_sentence": None,
    "summary": "횡성군이 치유의 숲을 조성한다.",
    "budget_stage": 1,
    "budget_amount_krw": None,
    "expected_open_text": None,
    "expected_open_date": None,
    "dept_name": None,
    "dept_evidence": None,
    "published_at": None,
}


def _run(monkeypatch: pytest.MonkeyPatch, found: dict[str, list[str]], broken: set[str]) -> list[str]:
    """네이버, 원문 수집, Bedrock 을 가짜로 바꾸고 수집 스크립트 실행, 원문을 받은 주소 반환"""
    fetched: list[str] = []

    async def _search_news(query: str, limit: int, since: Any = None) -> list[tuple[str, str]]:
        """검색어마다 정해 둔 주소, 제목은 주소에 따라 검색어나 단계 낱말이 빠진 것"""
        compact = "".join(query.split())
        titles = {"/off": "인사 발령", "/run": f"{compact} 이용객 만족"}
        return [(url, next((title for mark, title in titles.items() if mark in url), f"{compact} 조성")) for url in found.get(query, [])]

    async def _fetch(url: str) -> article.Article:
        """정해 둔 기사 값이나 수집 실패"""
        fetched.append(url)
        if url in broken:
            raise article.ArticleFetchError("수집 실패")
        return article.Article(title="횡성 치유의 숲 조성", body=_BODY, publisher="예시일보", published_at=None)

    async def _extract_json(system: str, text: str, schema: dict[str, Any]) -> dict[str, Any]:
        """정해 둔 추출 값"""
        return _EXTRACTION

    async def _embed(texts: list[str]) -> list[list[float]]:
        """문장마다 0번 축 단위 벡터"""
        return [[1.0] + [0.0] * 1023 for _ in texts]

    monkeypatch.setattr(naver, "search_news", _search_news)
    monkeypatch.setattr(article, "fetch", _fetch)
    monkeypatch.setattr(bedrock, "extract_json", _extract_json)
    monkeypatch.setattr(bedrock, "embed", _embed)
    monkeypatch.setattr(sys, "argv", ["collect_news"])
    asyncio.run(collect_news.main())
    return fetched


def test_제목에_검색어와_단계_낱말이_있는_새_기사만_분석해_적재하고_다시_돌리면_원문을_받지_않는다(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]):
    first, second, broken = "https://news.example.com/1", "https://news.example.com/2", "https://news.example.com/3"
    found = {utils.NEWS_KEYWORDS[0]: [first, broken, "javascript:void(0)", "https://news.example.com/off", "https://news.example.com/run"], utils.NEWS_KEYWORDS[1]: [first, second]}

    fetched = _run(monkeypatch, found, {broken})

    assert fetched == [first, broken, second]
    assert "기사 3건을 찾아 새 기사 3건 가운데 2건을 접수해 분석했습니다." in capsys.readouterr().out
    with database.transaction() as session:
        signals = {signal.article_url: signal for signal in session.scalars(select(Signal))}
    assert set(signals) == {first, second}
    assert all(signal.analysis_status == AnalysisStatus.DONE and signal.submitted_by_id is None for signal in signals.values())

    assert _run(monkeypatch, found, {broken}) == [broken]
