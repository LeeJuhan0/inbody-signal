import argparse
import asyncio
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

from app.bids import service as bids_service
from app.clients import postgres
from app.signals import service as signals_service

_DATA_DIR = Path(__file__).resolve().parent.parent / "research" / "data"


async def main() -> None:
    """연구용 평가 데이터와 입찰공고를 DB로 옮기는 진입점"""
    parser = argparse.ArgumentParser(description="research/data 의 평가 데이터 79건과 입찰공고를 DB 로 옮긴다.")
    parser.add_argument("--schema", type=Path, default=_DATA_DIR / "schema.sql")
    parser.add_argument("--embeddings", type=Path, default=_DATA_DIR / "embeddings_amazon.titan-embed-text-v2_0.json")
    arguments = parser.parse_args()

    source = sqlite3.connect(":memory:")
    source.row_factory = sqlite3.Row
    source.executescript(arguments.schema.read_text(encoding="utf-8"))
    chunks: dict[int, list[tuple[str, str]]] = defaultdict(list)
    for chunk in source.execute("SELECT signal_eval_id, slot, text FROM signal_chunk"):
        chunks[chunk["signal_eval_id"]].append((chunk["slot"], chunk["text"]))
    embeddings = json.loads(arguments.embeddings.read_text(encoding="utf-8")) if arguments.embeddings.exists() else {}

    async with postgres.transaction() as session:
        notice_count = await bids_service.import_research_notices(session, source.execute("SELECT * FROM bid_notice").fetchall())
        eval_count = await signals_service.import_research_evals(
            session, source.execute("SELECT * FROM signal_eval").fetchall(), chunks, embeddings
        )
    sys.stdout.write(f"입찰공고 {notice_count}건, 평가 데이터 {eval_count}건을 옮겼습니다.\n")
    return None


if __name__ == "__main__":
    asyncio.run(main())
