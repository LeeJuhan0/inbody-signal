import asyncio
import sys
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.core import clock
from app.cases.models import SignalEval
from scripts import import_research_dataset
from tests import database


@pytest.fixture
def research_dataset(monkeypatch: pytest.MonkeyPatch) -> None:
    """연구 데이터 79건을 오늘 확정된 것으로 옮겨 두기"""
    monkeypatch.setattr(sys, "argv", ["import_research_dataset"])
    asyncio.run(import_research_dataset.main())
    with database.transaction() as session:
        session.execute(update(SignalEval).values(confirmed_at=clock.today_kst()))


def test_판정_품질은_연구_데이터_79건의_알려진_값과_같다(
    client: TestClient, admin_headers: dict[str, str], research_dataset: None
):
    response = client.get("/api/admin/evaluation", headers=admin_headers)

    data = response.json()["data"]
    today = clock.today_kst()
    rule_filter = data["ruleFilter"]
    assert response.status_code == 200
    assert data["period"]["to"] == today.isoformat()
    assert date.fromisoformat(data["period"]["from"]) < today - timedelta(days=363)
    assert (data["sampleSize"], data["lowSample"]) == (79, False)
    assert rule_filter["loweredPrecision"] == {"value": 0.909, "count": 40, "total": 44}
    assert rule_filter["missedPreArticles"]["count"] == 1
    assert len(rule_filter["missedPreArticles"]["caseIds"]) == 1
    assert rule_filter["procurementMatch"] == {
        "positiveFound": {"value": 1.0, "count": 23, "total": 23},
        "postOpeningAlreadyOrdered": {"value": 0.875, "count": 21, "total": 24},
    }
    assert rule_filter["restoreCount"] == 0
    assert rule_filter["topicTypeByLabel"] == [
        {"topicType": "planning", "positive": 20, "negative": 12, "irrelevant": 0},
        {"topicType": "opening", "positive": 2, "negative": 9, "irrelevant": 3},
        {"topicType": "operating", "positive": 0, "negative": 9, "irrelevant": 0},
        {"topicType": "other", "positive": 1, "negative": 6, "irrelevant": 17},
    ]
    assert data["similarity"] == {"preArticleAuc": None, "runs": []}
    assert data["clustering"] == {"autoCount": 0, "mergeCount": 0, "splitCount": 0}
    assert data["dataset"] == {
        "total": 79,
        "byLabel": {"positive": 23, "negative": 36, "irrelevant": 20},
        "negativeByReason": {"postOpening": 24, "noNotice": 10, "itemMismatch": 2},
        "fedBackRows": 0,
    }


def test_규칙이_틀린_기사는_유형_순서로_여덟_줄이다(
    client: TestClient, admin_headers: dict[str, str], research_dataset: None
):
    response = client.get("/api/admin/evaluation/errors", params={"size": 5}, headers=admin_headers)
    second_page = client.get("/api/admin/evaluation/errors", params={"size": 5, "page": 2}, headers=admin_headers)

    data = response.json()["data"]
    items = data["items"] + second_page.json()["data"]["items"]
    assert response.status_code == 200
    assert data["page"] == {"page": 1, "size": 5, "totalItems": 8, "totalPages": 2}
    assert [item["errorType"] for item in items] == ["missedPreArticle"] + ["wronglyKept"] * 4 + ["procurementMiss"] * 3
    assert items[0]["label"] == "positive"
    assert items[0]["expected"] == "내려가지 않음(지금 연락 또는 지켜보기)"
    assert items[0]["actual"] == "내려감: 무관"
    assert items[0]["reason"] == "주제 유형이 기타로 분류됐다. 실제로는 발주가 확인된 기사다."
    assert {item["actual"] for item in items[1:5]} == {"내려가지 않음: 지켜보기"}
    assert all(item["expected"] == "발주 이력 확인: 이미 발주됨" for item in items[5:])


def test_기간_밖의_평가_행은_세지_않고_표본이_적으면_알린다(
    client: TestClient, admin_headers: dict[str, str], research_dataset: None
):
    with database.transaction() as session:
        two_years_ago = clock.today_kst() - timedelta(days=730)
        session.execute(update(SignalEval).values(confirmed_at=two_years_ago))

    data = client.get("/api/admin/evaluation", headers=admin_headers).json()["data"]
    errors = client.get("/api/admin/evaluation/errors", headers=admin_headers).json()["data"]

    assert (data["sampleSize"], data["lowSample"]) == (0, True)
    assert data["ruleFilter"]["loweredPrecision"] == {"value": None, "count": 0, "total": 0}
    assert (errors["items"], errors["sampleSize"]) == ([], 0)


def test_판정_품질의_기간이_거꾸로면_400이고_관리자가_아니면_403이다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str]
):
    reversed_period = {"from": "2026-07-02", "to": "2026-07-01"}

    assert client.get("/api/admin/evaluation", params=reversed_period, headers=admin_headers).status_code == 400
    assert client.get("/api/admin/evaluation/errors", params={"size": 0}, headers=admin_headers).status_code == 400
    assert client.get("/api/admin/evaluation", headers=auth_headers).status_code == 403
