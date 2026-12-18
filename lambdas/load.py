import asyncio
import json
import time
from datetime import date
from typing import Any

from app.feed import service as feed_service
from lambdas import runtime


async def _load(url: str) -> None:
    """기사 하나를 접수하고 분석해 서버에 저장 요청"""
    accepted = await runtime.call_server("POST", "/articles", {"url": url})

    if accepted is None or accepted["signalId"] is None:
        return None

    path = f"/articles/{accepted['signalId']}"
    started = time.monotonic()
    known = accepted["publishedAtKnown"]
    try:
        published_at = date.fromisoformat(accepted["publishedAt"]) if known else None
        raw, vectors = await feed_service.extract_raw(accepted["title"], accepted["body"], published_at)
        latency_ms = int((time.monotonic() - started) * 1000)
        body = {"raw": raw, "vectors": vectors, "publishedAtKnown": known, "latencyMs": latency_ms}
        await runtime.call_server("PUT", f"{path}/analysis", body)
    except Exception as error:
        await runtime.call_server("PUT", f"{path}/failure", {"reason": type(error).__name__})
        raise
    return None


def handler(event: dict[str, Any], context: object) -> None:
    """SQS 가 기사 한 건씩 넘기는 적재 진입점"""
    runtime.load_settings()
    for record in event["Records"]:
        asyncio.run(_load(json.loads(record["body"])["url"]))
    return None
