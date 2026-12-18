import asyncio
import json
import os
from datetime import timedelta
from typing import Any

import boto3

from app.core import clock
from app.feed import service as feed_service
from lambdas import runtime

_LIMIT_PER_KEYWORD = 100
_WINDOW_MINUTES = 90
_BATCH_SIZE = 10


async def _collect() -> dict[str, int]:
    """최근 기사 주소를 찾아 새 주소만 큐에 넣기"""
    since = clock.now_utc() - timedelta(minutes=_WINDOW_MINUTES)
    urls = await feed_service.search_news(_LIMIT_PER_KEYWORD, since)
    new_urls = (await runtime.call_server("POST", "/articles/new-urls", {"urls": urls}) or {})["urls"] if urls else []
    queue = boto3.client("sqs")
    for start in range(0, len(new_urls), _BATCH_SIZE):
        entries = [
            {"Id": str(index), "MessageBody": json.dumps({"url": url})}
            for index, url in enumerate(new_urls[start : start + _BATCH_SIZE])
        ]
        failed = queue.send_message_batch(QueueUrl=os.environ["QUEUE_URL"], Entries=entries).get("Failed")

        if failed:
            raise RuntimeError(f"큐에 넣지 못한 기사 {len(failed)}건")

    return {"found": len(urls), "queued": len(new_urls)}


def handler(event: dict[str, Any], context: object) -> dict[str, int]:
    """EventBridge 가 30분마다 부르는 수집 진입점"""
    runtime.load_settings()
    return asyncio.run(_collect())
