from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.inquiries.enums import InquiryStatus, InquiryType
from app.inquiries.models import Inquiry
from tests import database

_URL = "/api/inquiries"
_BODY = {"type": "bug", "title": "공고 링크가 열리지 않습니다", "content": "링크를 누르면 빈 화면이 나옵니다."}


def _saved() -> list[Inquiry]:
    """저장된 문의 전부"""
    with database.transaction() as session:
        return list(session.scalars(select(Inquiry)))


def test_문의하면_201이고_미처리_상태로_저장된다(client: TestClient, auth_headers: dict[str, str]):
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    me = UUID(jwt.decode(token, options={"verify_signature": False})["sub"])

    response = client.post(_URL, json=_BODY, headers=auth_headers)

    saved = _saved()[0]
    data = response.json()["data"]
    assert response.status_code == 201
    assert data["inquiryId"] == str(saved.id)
    assert data["createdAt"].endswith("Z")
    assert set(data) == {"inquiryId", "createdAt"}
    assert (saved.author_id, saved.type, saved.status) == (me, InquiryType.BUG, InquiryStatus.OPEN)
    assert (saved.title, saved.content) == (_BODY["title"], _BODY["content"])


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"type": "complaint"}, "type"),
        ({"title": "  "}, "title"),
        ({"title": "가" * 101}, "title"),
        ({"content": ""}, "content"),
        ({"content": "가" * 2001}, "content"),
    ],
)
def test_종류가_틀리거나_제목과_내용이_범위_밖이면_400이고_저장하지_않는다(
    client: TestClient, auth_headers: dict[str, str], change: dict[str, str], field: str
):
    response = client.post(_URL, json={**_BODY, **change}, headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"field": field}
    assert _saved() == []


def test_제목_100자와_내용_2000자는_접수된다(client: TestClient, auth_headers: dict[str, str]):
    response = client.post(_URL, json={"type": "other", "title": "가" * 100, "content": "나" * 2000}, headers=auth_headers)

    assert response.status_code == 201


def test_토큰이_없으면_401이다(client: TestClient):
    assert client.post(_URL, json=_BODY).status_code == 401


def test_한_사용자가_1분에_문의를_3건_넘게_보내면_429이고_저장하지_않는다(client: TestClient, auth_headers: dict[str, str]):
    for _ in range(3):
        client.post("/api/inquiries", json=_BODY, headers=auth_headers)

    limited = client.post("/api/inquiries", json=_BODY, headers=auth_headers)

    assert (limited.status_code, limited.json()["error"]["code"]) == (429, "RATE_LIMITED")
    assert limited.headers["Retry-After"] == "60"
    assert len(_saved()) == 3
