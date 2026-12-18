from collections.abc import Callable
from uuid import UUID

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.deals.enums import DealStage, PurchaseRoute
from app.deals.models import DealStageHistory
from app.signals.enums import EvalLabel, LabelSource, Tier
from app.cases.models import SignalSimilarCase
from app.cases.models import SignalChunk, SignalEval
from tests.app.deals.test_claim_api import _headers_of, _user_id_of
from tests.app.deals.test_deal_read_api import _deal_id_of
from tests import database

BOUGHT = {
    "inbodyWon": False,
    "orgPurchased": "yes",
    "purchaseRoute": "bid",
    "bidNoticeNo": "R26BK01710909-000",
    "note": "낙찰 업체는 다른 곳.",
}
NOT_BOUGHT = {"inbodyWon": False, "orgPurchased": "no", "purchaseRoute": "none"}


def _evals() -> list[SignalEval]:
    """저장된 평가 데이터 행 전부"""
    with database.transaction() as session:
        return list(session.scalars(select(SignalEval)))


def _eval_chunk_slots(signal_eval_id: UUID) -> list[str]:
    """평가 행에 딸린 청크의 칸 이름"""
    with database.transaction() as session:
        statement = select(SignalChunk.slot).where(SignalChunk.signal_eval_id == signal_eval_id)
        return sorted(session.scalars(statement))


def test_기관이_구매했으면_종결되고_양성_평가_행과_청크가_생긴다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(chunks={"budget": "예산 30억", "open": "8월 준공"})
    client.post(f"/api/signals/{signal_id}/claim", headers=auth_headers)
    deal_id = _deal_id_of(signal_id)

    response = client.post(f"/api/deals/{deal_id}/result", json=BOUGHT, headers=auth_headers)

    data = response.json()["data"]
    assert response.status_code == 200
    assert (data["dealId"], data["stage"]) == (str(deal_id), "closed")
    assert (data["evalRowCreated"], data["label"]) == (True, "positive")
    assert data["result"]["recordedAt"]
    assert {key: data["result"][key] for key in BOUGHT} == BOUGHT
    row = _evals()[0]
    assert (row.signal_id, row.label, row.label_source) == (signal_id, EvalLabel.POSITIVE, LabelSource.DEAL_RESULT)
    assert (row.purchase_route, row.bid_notice_no) == (PurchaseRoute.BID, "R26BK01710909-000")
    assert (row.article_title, row.org_name, row.predicted_tier) == ("치유의 숲 조성", "예시시", Tier.NOW)
    assert _eval_chunk_slots(row.id) == ["budget", "open"]
    with database.transaction() as session:
        stages = session.scalars(select(DealStageHistory.stage).where(DealStageHistory.deal_id == deal_id)).all()
        assert DealStage.CLOSED in stages


def test_구매하지_않았거나_모르면_평가_행을_넣지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    unknown = {"inbodyWon": False, "orgPurchased": "unknown", "purchaseRoute": "unknown"}

    for body in (NOT_BOUGHT, unknown):
        deal_id = _deal_id_of(make_signal(owner_id=me))
        data = client.post(f"/api/deals/{deal_id}/result", json=body, headers=auth_headers).json()["data"]

        assert (data["stage"], data["evalRowCreated"], data["label"]) == ("closed", False, None)
    assert _evals() == []


def test_다시_보내면_덮어쓰고_평가_행은_늘지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    client.post(f"/api/deals/{deal_id}/result", json=BOUGHT, headers=auth_headers)
    won = {"inbodyWon": True, "orgPurchased": "yes", "purchaseRoute": "privateContract", "contractAmountKrw": 12000000}

    data = client.post(f"/api/deals/{deal_id}/result", json=won, headers=auth_headers).json()["data"]

    assert (data["evalRowCreated"], data["label"]) == (False, "positive")
    assert (data["result"]["contractAmountKrw"], data["result"]["bidNoticeNo"]) == (12000000, None)
    rows = _evals()
    assert len(rows) == 1
    assert (rows[0].purchase_route, rows[0].bid_notice_no) == (PurchaseRoute.PRIVATE_CONTRACT, None)
    with database.transaction() as session:
        closed = select(func.count()).where(DealStageHistory.deal_id == deal_id, DealStageHistory.stage == "closed")
        assert session.scalar(closed) == 1


def test_구매함을_구매_안_함으로_고치면_평가_행과_청크와_참고_사례_연결이_지워진다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(owner_id=_user_id_of(auth_headers), chunks={"budget": "예산 30억"})
    other_signal_id = make_signal()
    deal_id = _deal_id_of(signal_id)
    client.post(f"/api/deals/{deal_id}/result", json=BOUGHT, headers=auth_headers)
    with database.transaction() as session:
        session.add(SignalSimilarCase(signal_id=other_signal_id, rank=1, signal_eval_id=_evals()[0].id))

    data = client.post(f"/api/deals/{deal_id}/result", json=NOT_BOUGHT, headers=auth_headers).json()["data"]

    assert (data["evalRowCreated"], data["label"]) == (False, None)
    assert data["result"]["orgPurchased"] == "no"
    assert _evals() == []
    with database.transaction() as session:
        assert session.scalar(select(func.count()).select_from(SignalSimilarCase)) == 0
        assert session.scalar(select(func.count()).where(SignalChunk.signal_eval_id.is_not(None))) == 0
        assert session.scalar(select(func.count()).where(SignalChunk.signal_id == signal_id)) == 1


def test_운영자가_나라장터로_확인한_평가_행은_담당자_결과로_바뀌지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(owner_id=_user_id_of(auth_headers))
    deal_id = _deal_id_of(signal_id)
    client.post(f"/api/deals/{deal_id}/result", json=BOUGHT, headers=auth_headers)
    with database.transaction() as session:
        session.scalars(select(SignalEval)).one().label_source = LabelSource.G2B_VERIFIED

    data = client.post(f"/api/deals/{deal_id}/result", json=NOT_BOUGHT, headers=auth_headers).json()["data"]

    assert (data["evalRowCreated"], data["label"]) == (False, "positive")
    assert len(_evals()) == 1


def test_입찰_구매인데_공고번호가_없으면_400이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    body = {"inbodyWon": False, "orgPurchased": "yes", "purchaseRoute": "bid"}

    response = client.post(f"/api/deals/{deal_id}/result", json=body, headers=auth_headers)

    assert (response.status_code, response.json()["error"]["code"]) == (400, "BID_NOTICE_NO_REQUIRED")
    assert client.get(f"/api/deals/{deal_id}", headers=auth_headers).json()["data"]["stage"] == "assigned"


def test_값의_조합이_맞지_않으면_400이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))
    bodies = (
        {"inbodyWon": True, "orgPurchased": "no", "purchaseRoute": "none"},
        {"inbodyWon": False, "orgPurchased": "no", "purchaseRoute": "mall"},
        {"inbodyWon": False, "orgPurchased": "yes", "purchaseRoute": "none"},
        {"inbodyWon": False, "orgPurchased": "yes", "purchaseRoute": "mall", "contractAmountKrw": 1},
        {"inbodyWon": True, "orgPurchased": "yes", "purchaseRoute": "mall", "contractAmountKrw": -1},
        {"inbodyWon": False, "orgPurchased": "maybe", "purchaseRoute": "mall"},
        {"orgPurchased": "yes", "purchaseRoute": "mall"},
    )

    for body in bodies:
        response = client.post(f"/api/deals/{deal_id}/result", json=body, headers=auth_headers)

        assert (response.status_code, response.json()["error"]["code"]) == (400, "INVALID_REQUEST"), body


def test_담당자_본인이_아니면_403이고_없는_건은_404다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    deal_id = _deal_id_of(make_signal(owner_id=_user_id_of(auth_headers)))

    other = client.post(f"/api/deals/{deal_id}/result", json=NOT_BOUGHT, headers=_headers_of(make_user("kim")))
    missing = client.post(
        "/api/deals/019b2a4e-7c31-7d5a-9f3e-2b6c8d1e4f70/result", json=NOT_BOUGHT, headers=auth_headers
    )

    assert (other.status_code, other.json()["error"]["code"]) == (403, "FORBIDDEN")
    assert missing.status_code == 404
