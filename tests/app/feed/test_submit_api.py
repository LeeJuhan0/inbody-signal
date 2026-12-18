from collections.abc import Callable
from datetime import date, timedelta
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.bids.models import BidNotice
from app.core import clock, ids
from app.organizations.models import Organization, OrganizationAlias
from app.feed.enums import AnalysisStatus, EvalLabel
from app.feed.models import Signal, SignalAnalysis, SignalAnalysisHistory
from app.cases.models import SignalSimilarCase
from app.cases.models import SignalChunk, SignalEval
from tests import database
from tests.app.conftest import ARTICLE_BODY, unit_vector

_URL = "https://news.example.com/articles/1"
def _make_case(title: str, axis: int, article_url: str | None = None) -> UUID:
    """요약 청크 하나를 가진 평가 데이터 한 건 저장"""
    case_id = ids.new_id()
    with database.transaction() as session:
        session.add(
            SignalEval(
                id=case_id,
                article_url=article_url or f"https://news.example.com/cases/{case_id}",
                article_title=title,
                published_at=date(2025, 3, 1),
                org_name="예시군",
                label=EvalLabel.POSITIVE,
                confirmed_at=date(2025, 9, 1),
            )
        )
        session.flush()
        session.add(SignalChunk(signal_eval_id=case_id, slot="summary", text=title, embedding=unit_vector(axis)))
    return case_id


def _submit(client: TestClient, headers: dict[str, str], **body: Any) -> Any:
    """기사 넣기 요청"""
    return client.post("/api/signals", json={"url": _URL, **body}, headers=headers)


def test_주소를_넣으면_접수되고_분석이_끝난_카드를_조회한다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]
):
    response = _submit(client, auth_headers)

    assert response.status_code == 202
    signal_id = response.json()["data"]["signalId"]
    assert response.json()["data"] == {"signalId": signal_id, "status": "analyzing"}
    data = client.get(f"/api/signals/{signal_id}/analysis", headers=auth_headers).json()["data"]
    assert (data["status"], data["error"]) == ("done", None)
    assert data["signal"]["title"] == "횡성 치유의 숲 조성"
    assert data["signal"]["topicType"] == "planning"
    chunks = client.get("/api/cases/chunks", params={"signalIds": [signal_id]}, headers=auth_headers)
    assert chunks.json()["data"]["items"][0]["chunks"] == {
        "budgetAmount": "횡성군은 총사업비 48억 원을 들여 치유의 숲을 조성한다고 밝혔다.",
        "budgetStage": "군은 산림청 공모에 선정돼 국비를 확보했다.",
        "need": "치유센터에는 체성분 측정실이 들어선다.",
        "timeline": "오는 8월 준공이 목표다.",
        "summary": "횡성군이 치유의 숲을 만든다. 8월에 준공한다.",
    }
    feed = client.get("/api/signals?tier=watch", headers=auth_headers).json()["data"]
    assert [item["id"] for item in feed["items"]] == [signal_id]


def test_분석_값과_이력과_기관이_함께_저장된다(client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]):
    signal_id = UUID(_submit(client, auth_headers).json()["data"]["signalId"])

    with database.transaction() as session:
        signal = session.get(Signal, signal_id)
        saved = session.get(SignalAnalysis, signal_id)
        histories = session.scalars(select(SignalAnalysisHistory)).all()
        organization = session.scalars(select(Organization)).one()
        alias = session.scalars(select(OrganizationAlias)).one()
    assert signal.published_at == analysis["published_at"]
    assert signal.publisher == "예시일보"
    assert (saved.budget_stage, saved.budget_amount_krw, saved.dept_name) == (3, 4_800_000_000, "산림녹지과")
    assert saved.organization_id == organization.id
    assert (organization.name, alias.alias) == ("강원특별자치도 횡성군", "강원특별자치도횡성군")
    assert [history.signal_id for history in histories] == [signal_id]


def test_분석이_끝나면_수집해_둔_공고와_바로_대조한다(client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]):
    with database.transaction() as session:
        session.add(
            BidNotice(
                bid_notice_no="R26BK00000001-000",
                notice_date=analysis["published_at"] - timedelta(days=30),
                title="횡성 치유의 숲 체성분분석기 구입",
                demand_org="강원특별자치도 횡성군",
            )
        )

    signal_id = _submit(client, auth_headers).json()["data"]["signalId"]

    card = client.get(f"/api/signals/{signal_id}/analysis", headers=auth_headers).json()["data"]["signal"]
    procurements = client.get("/api/bids/procurements", params={"signalIds": [signal_id]}, headers=auth_headers)
    assert (card["tier"], card["loweredReason"]) == ("lowered", "alreadyOrdered")
    assert procurements.json()["data"]["items"][0]["status"] == "alreadyOrdered"


def test_본문에_없는_문장은_지어낸_것으로_보고_비운다(client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]):
    analysis["extraction"] |= {
        "need_sentence": "체성분 분석기 10대를 구매할 계획이다.",
        "dept_name": "보건정책과",
        "dept_evidence": "보건정책과가 맡는다.",
    }

    signal_id = _submit(client, auth_headers).json()["data"]["signalId"]

    chunks = client.get("/api/cases/chunks", params={"signalIds": [signal_id]}, headers=auth_headers)
    assert chunks.json()["data"]["items"][0]["chunks"]["need"] is None
    with database.transaction() as session:
        assert session.get(SignalAnalysis, UUID(signal_id)).dept_name is None


def test_참고_사례는_가까운_순으로_3건이고_같은_기사는_뺀다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]
):
    near_ids = [_make_case(f"가까운 사례 {index}", 0) for index in range(3)]
    _make_case("먼 사례", 5)
    _make_case("같은 기사", 0, article_url=_URL)

    signal_id = UUID(_submit(client, auth_headers).json()["data"]["signalId"])

    with database.transaction() as session:
        rows = session.scalars(select(SignalSimilarCase).order_by(SignalSimilarCase.rank)).all()
    assert [(row.signal_id, row.rank) for row in rows] == [(signal_id, 1), (signal_id, 2), (signal_id, 3)]
    assert [row.signal_eval_id for row in rows] == sorted(near_ids)


def test_이미_등록된_주소는_409와_기존_기사_id를_준다(client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]):
    signal_id = _submit(client, auth_headers).json()["data"]["signalId"]

    response = _submit(client, auth_headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SIGNAL_DUPLICATE"
    assert response.json()["error"]["details"] == {"signalId": signal_id}


def test_본문을_못_가져오면_422이고_직접_넣으면_접수된다(client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]):
    analysis["fetch_error"] = True
    analysis["extraction"] |= {"published_at": "2026-07-05"}

    failed = _submit(client, auth_headers)
    accepted = _submit(client, auth_headers, title="직접 넣은 제목", body=ARTICLE_BODY)

    assert (failed.status_code, failed.json()["error"]["code"]) == (422, "ARTICLE_FETCH_FAILED")
    assert accepted.status_code == 202
    with database.transaction() as session:
        signal = session.scalars(select(Signal)).one()
    assert (signal.title, signal.published_at, signal.analysis_status) == (
        "직접 넣은 제목",
        date(2026, 7, 5),
        AnalysisStatus.DONE,
    )
    assert analysis["fetched"] == 1


@pytest.mark.parametrize(
    "body",
    [
        {"url": "ftp://news.example.com/1"},
        {"url": "news.example.com/1"},
        {"url": _URL, "title": "제목만"},
        {"url": _URL, "body": "본문만"},
        {"url": _URL + "a" * 1000},
    ],
)
def test_주소_형식이_아니거나_제목과_본문_중_하나만_오면_400이다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any], body: dict[str, str]
):
    response = client.post("/api/signals", json=body, headers=auth_headers)

    assert (response.status_code, response.json()["error"]["code"]) == (400, "INVALID_REQUEST")


def test_분석에_실패한_기사는_실패로_보이고_다시_넣으면_같은_id로_분석한다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]
):
    analysis["extract_error"] = True
    signal_id = _submit(client, auth_headers).json()["data"]["signalId"]
    failed = client.get(f"/api/signals/{signal_id}/analysis", headers=auth_headers).json()["data"]
    analysis["extract_error"] = None

    retried = _submit(client, auth_headers)

    assert failed == {
        "signalId": signal_id,
        "status": "failed",
        "signal": None,
        "error": {"code": "ANALYSIS_FAILED", "message": "분석에 실패했습니다. 다시 시도해 주세요."},
    }
    assert (retried.status_code, retried.json()["data"]["signalId"]) == (202, signal_id)
    done = client.get(f"/api/signals/{signal_id}/analysis", headers=auth_headers).json()["data"]
    assert done["status"] == "done"


def test_분석이_5분_넘게_멈춘_기사는_실패로_보이고_다시_넣을_수_있다(
    client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(analysis_status=AnalysisStatus.ANALYZING)
    with database.transaction() as session:
        signal = session.get(Signal, signal_id)
        signal.article_url = _URL
        signal.updated_at = clock.now_utc() - timedelta(minutes=6)

    stuck = client.get(f"/api/signals/{signal_id}/analysis", headers=auth_headers).json()["data"]
    retried = _submit(client, auth_headers)

    assert stuck["status"] == "failed"
    assert (retried.status_code, retried.json()["data"]["signalId"]) == (202, str(signal_id))


def test_분석_중인_기사는_상태만_오고_피드에는_없다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(analysis_status=AnalysisStatus.ANALYZING)

    data = client.get(f"/api/signals/{signal_id}/analysis", headers=auth_headers).json()["data"]

    assert data == {"signalId": str(signal_id), "status": "analyzing", "signal": None, "error": None}


def test_없는_기사의_분석_상태는_404이고_로그인이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    missing = client.get(f"/api/signals/{ids.new_id()}/analysis", headers=auth_headers)
    anonymous = client.post("/api/signals", json={"url": _URL})

    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "SIGNAL_NOT_FOUND")
    assert anonymous.status_code == 401


def test_한_사용자가_1분에_기사를_5건_넘게_넣으면_429이다(client: TestClient, auth_headers: dict[str, str], analysis: dict[str, Any]):
    for index in range(5):
        client.post("/api/signals", json={"url": f"{_URL}{index}"}, headers=auth_headers)

    limited = client.post("/api/signals", json={"url": f"{_URL}5"}, headers=auth_headers)

    assert (limited.status_code, limited.json()["error"]["code"]) == (429, "RATE_LIMITED")
    assert limited.headers["Retry-After"] == "60"
