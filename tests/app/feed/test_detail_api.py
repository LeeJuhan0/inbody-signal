from collections.abc import Callable
from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.bids.models import BidNotice
from app.core import ids
from app.feed.enums import AnalysisStatus, EvalLabel, NegReason, TopicType
from app.feed.models import Signal
from app.cases.models import SignalSimilarCase
from app.cases.models import SignalChunk, SignalEval
from tests import database


def _make_case(
    title: str,
    label: EvalLabel = EvalLabel.POSITIVE,
    neg_reason: NegReason | None = None,
    notice_no: str | None = None,
    signal_id: UUID | None = None,
    win_result: str | None = None,
) -> UUID:
    """평가 데이터 한 행과 공고 저장"""
    case_id = ids.new_id()
    with database.transaction() as session:
        if notice_no is not None:
            session.add(
                BidNotice(bid_notice_no=notice_no, notice_date=date(2025, 6, 13), title="장비 구입", budget_krw=47000000)
            )
            session.flush()
        session.add(
            SignalEval(
                id=case_id,
                signal_id=signal_id,
                article_url=f"https://news.example.com/case/{case_id}",
                article_title=title,
                published_at=date(2025, 5, 27),
                org_name="예시군",
                facility_type="healingForest",
                label=label,
                neg_reason=neg_reason,
                bid_notice_no=notice_no,
                notice_date=date(2025, 6, 13) if notice_no else None,
                win_result=win_result,
                confirmed_at=date(2025, 7, 1),
            )
        )
    return case_id


def _link(signal_id: UUID, case_ids: list[UUID]) -> None:
    """기사에 참고 사례를 순위대로 연결"""
    with database.transaction() as session:
        session.add_all(
            SignalSimilarCase(signal_id=signal_id, rank=rank, signal_eval_id=case_id)
            for rank, case_id in enumerate(case_ids, start=1)
        )


def test_펼친_카드는_근거를_주고_참고_사례는_사례_조회가_준다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(chunks={"need": "치유센터를 갖춘다.", "timeline": "8월 준공", "summary": "요약"})
    ordered = _make_case("옥화 치유의 숲 준공", notice_no="R25BK00000001-000")
    post_opening = _make_case("평창 치유의 숲 개장", EvalLabel.NEGATIVE, NegReason.POST_OPENING)
    _link(signal_id, [ordered, post_opening])

    detail = client.get(f"/api/signals/{signal_id}", headers=auth_headers)
    response = client.get("/api/cases/similar", params={"signalId": str(signal_id)}, headers=auth_headers)

    data = response.json()["data"]
    assert (detail.status_code, response.status_code) == (200, 200)
    assert (detail.json()["data"]["id"], detail.json()["data"]["tier"]) == (str(signal_id), "now")
    assert (detail.json()["data"]["keywords"], detail.json()["data"]["evidenceSentence"]) == ([], None)
    assert data["similarCases"] == [
        {
            "caseId": str(ordered),
            "title": "옥화 치유의 숲 준공",
            "orgName": "예시군",
            "publishedAt": "2025-05-27",
            "outcome": "ordered",
            "noticeDate": "2025-06-13",
            "leadDays": 17,
            "budgetKrw": 47000000,
        },
        {
            "caseId": str(post_opening),
            "title": "평창 치유의 숲 개장",
            "orgName": "예시군",
            "publishedAt": "2025-05-27",
            "outcome": "postOpening",
            "noticeDate": None,
            "leadDays": None,
            "budgetKrw": None,
        },
    ]
    assert data["watchPoints"] == [
        {"type": "emptyChunk", "slot": "budgetAmount", "message": "사업비가 기사에 없습니다. 기관에 확인하세요."},
        {"type": "emptyChunk", "slot": "budgetStage", "message": "예산 단계가 기사에 없습니다. 기관에 확인하세요."},
    ]
    assert "similarity" not in response.text


def test_가장_비슷한_사례가_음성이면_그_사례를_알린다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    chunks = {"budget_amount": "30억", "budget_stage": "확정", "need": "필요", "timeline": "8월"}
    signal_id = make_signal(chunks=chunks)
    _link(signal_id, [_make_case("평창 치유의 숲 개장", EvalLabel.NEGATIVE, NegReason.POST_OPENING), _make_case("옥화")])

    data = client.get("/api/cases/similar", params={"signalId": str(signal_id)}, headers=auth_headers).json()["data"]

    assert data["watchPoints"] == [
        {
            "type": "negativeNeighbor",
            "slot": None,
            "message": '가장 비슷한 사례 "평창 치유의 숲 개장"의 결과는 사후 기사입니다.',
        }
    ]


def test_무관_사례도_참고_사례에_나오고_음성_이웃으로_알리지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(topic_type=TopicType.OTHER)
    _link(signal_id, [_make_case("숲 해설 행사", EvalLabel.IRRELEVANT)])

    data = client.get("/api/cases/similar", params={"signalId": str(signal_id)}, headers=auth_headers).json()["data"]

    assert data["similarCases"][0]["outcome"] == "irrelevant"
    assert [point["type"] for point in data["watchPoints"]].count("negativeNeighbor") == 0
    assert client.get(f"/api/signals/{signal_id}", headers=auth_headers).json()["data"]["loweredReason"] == "irrelevant"


def test_없거나_분석_중인_기사의_상세는_404다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    analyzing = make_signal(analysis_status=AnalysisStatus.ANALYZING)

    for signal_id in (analyzing, ids.new_id()):
        response = client.get(f"/api/signals/{signal_id}", headers=auth_headers)

        assert (response.status_code, response.json()["error"]["code"]) == (404, "SIGNAL_NOT_FOUND")
    assert client.get(f"/api/signals/{analyzing}").status_code == 401


def test_사례_상세는_본문과_강조_위치와_공고_결과를_준다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal()
    body = "남원시는 센터를 짓는다. 건강생활지원센터는 2025년 7월에 개관한다."
    case_id = _make_case("남원시 의료접근성 강화", notice_no="R25BK00854354-000", signal_id=signal_id, win_result="유찰")
    with database.transaction() as session:
        session.get_one(Signal, signal_id).body = body
        session.add(SignalChunk(signal_eval_id=case_id, slot="timeline", text="건강생활지원센터는 2025년 7월에 개관한다."))
        session.add(SignalChunk(signal_eval_id=case_id, slot="summary", text="남원시는 센터를 짓는다."))
        session.add(SignalChunk(signal_eval_id=case_id, slot="need", text="본문에 없는 문장"))

    response = client.get(f"/api/cases/{case_id}", headers=auth_headers)

    data = response.json()["data"]
    assert response.status_code == 200
    assert (data["caseId"], data["publisher"], data["outcome"]) == (str(case_id), "예시일보", "ordered")
    assert data["body"] == body
    assert data["highlights"] == [{"slot": "timeline", "start": 14, "end": len(body)}]
    assert data["result"] == {
        "noticeNo": "R25BK00854354-000",
        "noticeTitle": "장비 구입",
        "noticeDate": "2025-06-13",
        "budgetKrw": 47000000,
        "winnerType": "failedBid",
    }
    assert data["notes"] == ["기사에서 공고까지 17일 걸렸다."]


def test_본문과_공고가_없는_사례는_원문_주소만_준다(client: TestClient, auth_headers: dict[str, str]):
    case_id = _make_case("평창 치유의 숲 개장", EvalLabel.NEGATIVE, NegReason.NO_NOTICE)

    data = client.get(f"/api/cases/{case_id}", headers=auth_headers).json()["data"]

    assert (data["body"], data["highlights"], data["result"], data["notes"]) == (None, [], None, [])
    assert (data["outcome"], data["publisher"]) == ("noNotice", None)
    assert data["articleUrl"] == f"https://news.example.com/case/{case_id}"


def test_없는_사례는_404이고_토큰이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    missing = client.get(f"/api/cases/{ids.new_id()}", headers=auth_headers)

    assert (missing.status_code, missing.json()["error"]["code"]) == (404, "CASE_NOT_FOUND")
    assert client.get(f"/api/cases/{ids.new_id()}").status_code == 401
