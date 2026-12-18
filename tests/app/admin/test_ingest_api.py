import asyncio
from typing import Any
from uuid import UUID

from fastapi.testclient import TestClient

from app import deps
from app.signals import service as signals_service

_URL = "https://news.example.com/ingest"


def test_적재에_성공한_기사는_걸린_시간과_함께_최근_목록에_나온다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str], analysis: dict[str, Any]
):
    client.post("/api/signals", json={"url": _URL}, headers=auth_headers)

    data = client.get("/api/admin/ingest", headers=admin_headers).json()["data"]

    assert (data["windowHours"], data["succeededCount"], data["failures"]) == (24, 1, [])
    assert data["perHalfHour"] == 0.02
    assert len(data["recent"]) == 1
    assert data["recent"][0]["latencyMs"] == data["avgLatencyMs"]


def test_분석에_실패한_기사는_사유와_시도_횟수가_실패_목록에_남는다(
    client: TestClient, auth_headers: dict[str, str], admin_headers: dict[str, str], analysis: dict[str, Any], monkeypatch: Any
):
    async def _broken(*_: Any) -> None:
        """분석 추출이 항상 실패"""
        raise TimeoutError()

    signal_id = client.post("/api/signals", json={"url": _URL}, headers=auth_headers).json()["data"]["signalId"]
    monkeypatch.setattr(signals_service, "extract", _broken)
    for _ in range(2):
        asyncio.run(deps.analyze_signal(UUID(signal_id), True))

    data = client.get("/api/admin/ingest", headers=admin_headers).json()["data"]

    assert [(row["signalId"], row["reason"], row["attemptCount"]) for row in data["failures"]] == [(signal_id, "TimeoutError", 3)]
    assert data["recent"] == []


def test_적재_현황은_관리자만_본다(client: TestClient, auth_headers: dict[str, str]):
    assert client.get("/api/admin/ingest", headers=auth_headers).status_code == 403
