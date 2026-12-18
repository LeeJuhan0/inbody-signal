from collections.abc import Callable
from uuid import UUID

from fastapi.testclient import TestClient

from app.core import ids


def test_조달_대조가_있는_기사만_요약과_첫_공고가_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    ordered = make_signal(ordered_notice_title="체성분분석기 구매")
    plain = make_signal()

    params = {"signalIds": [str(ordered), str(plain)]}
    items = client.get("/api/bids/procurements", params=params, headers=auth_headers).json()["data"]["items"]

    assert [item["signalId"] for item in items] == [str(ordered)]
    assert (items[0]["status"], items[0]["firstNoticeDate"], items[0]["orgNoticeCount"]) == ("alreadyOrdered", "2026-05-02", 3)
    assert items[0]["noticeTitle"] == "체성분분석기 구매"
    assert items[0]["noticeUrl"].startswith("https://g2b.example.com/R26BK")


def test_공고_번호로_공고의_이름과_주소를_찾는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    ordered = make_signal(ordered_notice_title="체성분분석기 구매")
    procurements = client.get("/api/bids/procurements", params={"signalIds": [str(ordered)]}, headers=auth_headers)
    notice_url = procurements.json()["data"]["items"][0]["noticeUrl"]
    notice_no = notice_url.rsplit("/", 1)[-1]

    items = client.get("/api/bids/notices", params={"noticeNos": [notice_no, "R00BK00000000"]}, headers=auth_headers).json()["data"]["items"]

    assert items == [{"noticeNo": notice_no, "title": "체성분분석기 구매", "noticeUrl": notice_url}]


def test_묶음_조회는_id가_없으면_400이고_토큰이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    assert client.get("/api/bids/procurements", headers=auth_headers).status_code == 400
    assert client.get("/api/bids/notices", headers=auth_headers).status_code == 400
    assert client.get("/api/bids/procurements", params={"signalIds": [str(ids.new_id())]}).status_code == 401
