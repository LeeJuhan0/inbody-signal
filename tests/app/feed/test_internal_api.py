from collections.abc import Iterator
from typing import Any
from uuid import UUID

import pytest
from fastapi.testclient import TestClient

from app.core import ids
from app.core.config import get_settings
from app.feed.enums import AnalysisStatus
from app.feed.models import Signal, SignalIngest
from tests import database
from tests.app.conftest import unit_vector

_URL = "https://news.example.com/articles/1"
_BASE = "/api/internal/articles"


@pytest.fixture
def internal_headers(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, str]]:
    """내부 토큰을 정해 두고 그 토큰 헤더를 준다"""
    monkeypatch.setenv("INTERNAL_TOKEN", "test-internal-token")
    get_settings.cache_clear()
    yield {"X-Internal-Token": "test-internal-token"}
    get_settings.cache_clear()


def _accept(client: TestClient, headers: dict[str, str]) -> dict[str, Any]:
    """수집 기사 접수 응답의 data"""
    return client.post(_BASE, json={"url": _URL}, headers=headers).json()["data"]


def test_접수한_기사에_분석을_보내면_분석_완료로_저장하고_걸린_시간을_남긴다(
    client: TestClient, internal_headers: dict[str, str], analysis: dict[str, Any]
):
    accepted = _accept(client, internal_headers)
    body = {"raw": analysis["extraction"], "vectors": [unit_vector(0)] * 5, "publishedAtKnown": True, "latencyMs": 4200}

    response = client.put(f"{_BASE}/{accepted['signalId']}/analysis", json=body, headers=internal_headers)

    assert (accepted["title"], accepted["publishedAtKnown"]) == ("횡성 치유의 숲 조성", True)
    assert response.status_code == 204
    with database.transaction() as session:
        signal_id = UUID(accepted["signalId"])
        assert session.get_one(Signal, signal_id).analysis_status == AnalysisStatus.DONE
        assert session.get_one(SignalIngest, signal_id).latency_ms == 4200


def test_이미_있는_기사는_접수하지_않고_새_주소_조회에서도_빠진다(
    client: TestClient, internal_headers: dict[str, str], analysis: dict[str, Any]
):
    _accept(client, internal_headers)
    other = "https://news.example.com/articles/2"

    again = _accept(client, internal_headers)
    new_urls = client.post(f"{_BASE}/new-urls", json={"urls": [_URL, other]}, headers=internal_headers)

    assert again["signalId"] is None
    assert new_urls.json()["data"] == {"urls": [other]}
    assert analysis["fetched"] == 1


def test_실패를_알리면_실패로_기록하고_다시_접수할_수_있다(
    client: TestClient, internal_headers: dict[str, str], analysis: dict[str, Any]
):
    signal_id = _accept(client, internal_headers)["signalId"]

    response = client.put(f"{_BASE}/{signal_id}/failure", json={"reason": "ThrottlingException"}, headers=internal_headers)

    assert response.status_code == 204
    with database.transaction() as session:
        ingest = session.get_one(SignalIngest, UUID(signal_id))
        assert (ingest.error_reason, ingest.attempt_count) == ("ThrottlingException", 1)
    assert _accept(client, internal_headers)["signalId"] == signal_id


def test_임베딩_수가_청크_수와_다르면_400이고_저장하지_않는다(
    client: TestClient, internal_headers: dict[str, str], analysis: dict[str, Any]
):
    signal_id = _accept(client, internal_headers)["signalId"]
    body = {"raw": analysis["extraction"], "vectors": [unit_vector(0)], "publishedAtKnown": True, "latencyMs": 1}

    response = client.put(f"{_BASE}/{signal_id}/analysis", json=body, headers=internal_headers)

    assert response.status_code == 400
    with database.transaction() as session:
        assert session.get_one(Signal, UUID(signal_id)).analysis_status == AnalysisStatus.ANALYZING


def test_내부_토큰이_없거나_틀리거나_서버에_설정이_없으면_401이다(
    client: TestClient, internal_headers: dict[str, str], auth_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
):
    for headers in ({}, {"X-Internal-Token": "wrong"}, auth_headers):
        assert client.post(_BASE, json={"url": _URL}, headers=headers).status_code == 401
        assert client.put(f"{_BASE}/{ids.new_id()}/failure", json={"reason": "x"}, headers=headers).status_code == 401
    monkeypatch.setenv("INTERNAL_TOKEN", "")
    get_settings.cache_clear()

    assert client.post(_BASE, json={"url": _URL}, headers={"X-Internal-Token": ""}).status_code == 401
