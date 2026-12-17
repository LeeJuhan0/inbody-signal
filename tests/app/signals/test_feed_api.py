from collections.abc import Callable
from datetime import timedelta
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient

from app.core import clock
from app.signals.enums import AnalysisStatus, TopicType

_URL = "/api/signals"


def _user_id_of(auth_headers: dict[str, str]) -> UUID:
    """토큰 헤더에 든 사용자 id"""
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    return UUID(jwt.decode(token, options={"verify_signature": False})["sub"])


def _titles(response) -> list[str]:
    """응답 카드의 제목 목록"""
    return [item["title"] for item in response.json()["data"]["items"]]


def test_기사는_한_탭에만_들어가고_탭별_건수가_함께_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal(title="지금")
    make_signal(title="시기 없음", days_until_open=None)
    make_signal(title="운영", topic_type=TopicType.OPERATING)
    make_signal(title="기타", topic_type=TopicType.OTHER)

    by_tier = {tier: client.get(_URL, params={"tier": tier}, headers=auth_headers) for tier in ("now", "watch", "lowered")}

    assert _titles(by_tier["now"]) == ["지금"]
    assert _titles(by_tier["watch"]) == ["시기 없음"]
    assert sorted(_titles(by_tier["lowered"])) == ["기타", "운영"]
    for response in by_tier.values():
        assert response.json()["data"]["counts"] == {"now": 1, "watch": 1, "lowered": 2}


def test_tier를_안_주면_지금_연락_탭이다(client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]):
    make_signal(title="지금")
    make_signal(title="시기 없음", days_until_open=None)

    response = client.get(_URL, headers=auth_headers)

    assert _titles(response) == ["지금"]


def test_카드에_판정과_원문_문장과_내_표시가_담긴다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    today = clock.today_kst()
    signal_id = make_signal(
        comment_author_ids=(me, me),
        saved_by_id=me,
        chunks={"need": "치유센터와 숲길을 갖춘다.", "summary": "시장이 현장을 점검했다.", "topic": "계획"},
    )

    response = client.get(_URL, headers=auth_headers)

    open_date = today + timedelta(days=30)
    assert response.status_code == 200
    assert response.json()["data"]["items"] == [
        {
            "id": str(signal_id),
            "title": "치유의 숲 조성",
            "publisher": "예시일보",
            "publishedAt": str(today - timedelta(days=1)),
            "orgName": "예시시",
            "facilityType": "healingForest",
            "topicType": "planning",
            "tier": "now",
            "tierReason": f"개소 예정 {open_date}(30일 남음), 담당자 없음",
            "loweredReason": None,
            "expectedOpenDate": str(open_date),
            "expectedOpenText": "오는 8월 준공",
            "budgetStage": 1,
            "budgetAmountKrw": None,
            "daysUntilOpen": 30,
            "chunks": {
                "budgetAmount": None,
                "budgetStage": None,
                "need": "치유센터와 숲길을 갖춘다.",
                "timeline": None,
                "summary": "시장이 현장을 점검했다.",
            },
            "procurement": {
                "status": "notFound",
                "firstNoticeDate": None,
                "noticeTitle": None,
                "noticeUrl": None,
                "orgNoticeCount": 0,
            },
            "department": {"name": None, "source": "unknown", "evidence": None, "phone": None, "sourceUrl": None},
            "priceRange": None,
            "owner": None,
            "commentCount": 2,
            "myMarks": {"liked": False, "saved": True},
            "articleUrl": f"https://news.example.com/{signal_id}",
            "duplicates": [],
                "overridden": False,
        }
    ]


def test_이미_발주된_기사는_내려간_탭에_사유와_공고가_함께_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal(ordered_notice_title="체성분분석기 구매")

    item = client.get(_URL, params={"tier": "lowered"}, headers=auth_headers).json()["data"]["items"][0]

    assert item["tier"] == "lowered"
    assert item["loweredReason"] == "alreadyOrdered"
    assert item["tierReason"] == "이미 발주됨: 공고 2026-05-02"
    assert item["procurement"]["status"] == "alreadyOrdered"
    assert item["procurement"]["firstNoticeDate"] == "2026-05-02"
    assert item["procurement"]["noticeTitle"] == "체성분분석기 구매"
    assert item["procurement"]["noticeUrl"].startswith("https://g2b.example.com/R26BK")
    assert item["procurement"]["orgNoticeCount"] == 3


def test_담당자가_있는_기사는_지켜보기_탭에_담당자와_함께_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    me = _user_id_of(auth_headers)
    make_signal(owner_id=me)

    item = client.get(_URL, params={"tier": "watch"}, headers=auth_headers).json()["data"]["items"][0]

    assert item["owner"] == {"userId": str(me), "name": "홍길동"}
    assert item["tierReason"] == "담당자 지정됨: 홍길동"


def test_개소일이_가까운_순이고_시기가_없으면_뒤다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal(title="시기 없음", days_until_open=None)
    make_signal(title="지남", days_until_open=-10)
    make_signal(title="먼 미래", days_until_open=400)

    response = client.get(_URL, params={"tier": "watch"}, headers=auth_headers)

    assert _titles(response) == ["지남", "먼 미래", "시기 없음"]


def test_개소일이_같으면_최근에_발행된_기사가_먼저다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal(title="오래된 기사", published_days_ago=9)
    make_signal(title="새 기사", published_days_ago=1)
    make_signal(title="더 가까운 개소", days_until_open=5, published_days_ago=20)

    response = client.get(_URL, headers=auth_headers)

    assert _titles(response) == ["더 가까운 개소", "새 기사", "오래된 기사"]


@pytest.mark.parametrize("status", [AnalysisStatus.ANALYZING, AnalysisStatus.FAILED])
def test_분석이_끝나지_않은_기사는_피드에_없다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], status: AnalysisStatus
):
    make_signal(analysis_status=status)

    data = client.get(_URL, headers=auth_headers).json()["data"]

    assert data["items"] == []
    assert data["counts"] == {"now": 0, "watch": 0, "lowered": 0}


def test_시설_유형으로_거르면_건수도_거른_뒤의_값이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal(title="치유의숲")
    make_signal(title="보건소", facility_type="publicHealthCenter")
    make_signal(title="보건소 운영", facility_type="publicHealthCenter", topic_type=TopicType.OPERATING)

    response = client.get(_URL, params={"facilityType": "publicHealthCenter"}, headers=auth_headers)

    assert _titles(response) == ["보건소"]
    assert response.json()["data"]["counts"] == {"now": 1, "watch": 0, "lowered": 1}


def test_페이지를_나눠_받고_전체_건수는_그_탭의_건수다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    for days in (10, 20, 30):
        make_signal(title=f"{days}일 뒤", days_until_open=days)
    make_signal(title="운영", topic_type=TopicType.OPERATING)

    first = client.get(_URL, params={"size": 2}, headers=auth_headers)
    second = client.get(_URL, params={"size": 2, "page": 2}, headers=auth_headers)

    assert _titles(first) == ["10일 뒤", "20일 뒤"]
    assert _titles(second) == ["30일 뒤"]
    assert second.json()["data"]["page"] == {"page": 2, "size": 2, "totalItems": 3, "totalPages": 2}


def test_범위를_벗어난_페이지는_오류가_아니라_빈_목록이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal()

    response = client.get(_URL, params={"page": 9}, headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["data"]["items"] == []
    assert response.json()["data"]["page"] == {"page": 9, "size": 20, "totalItems": 1, "totalPages": 1}


def test_기사가_없으면_전체_페이지_수는_0이다(client: TestClient, auth_headers: dict[str, str]):
    response = client.get(_URL, headers=auth_headers)

    assert response.json()["data"]["page"] == {"page": 1, "size": 20, "totalItems": 0, "totalPages": 0}


def test_다른_사람의_표시는_내_표시로_오지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], make_user: Callable[..., UUID]
):
    make_signal(saved_by_id=make_user(login_id="kim"))

    item = client.get(_URL, headers=auth_headers).json()["data"]["items"][0]

    assert item["myMarks"] == {"liked": False, "saved": False}


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"tier": "soon"}, "tier"),
        ({"page": 0}, "page"),
        ({"size": 0}, "size"),
        ({"size": 101}, "size"),
        ({"facilityType": "x" * 31}, "facilityType"),
    ],
)
def test_범위_밖의_값이면_400이고_문제_필드를_알린다(
    client: TestClient, auth_headers: dict[str, str], params: dict[str, str | int], field: str
):
    response = client.get(_URL, params=params, headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert response.json()["error"]["details"] == {"field": field}


def test_토큰이_없으면_401이다(client: TestClient):
    response = client.get(_URL)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
