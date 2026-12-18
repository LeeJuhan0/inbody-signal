import argparse
import asyncio
import sys
from datetime import date, timedelta

from app.bids import service as bids_service
from app.clients import postgres
from app.core import clock
from app.signals import service as signals_service

_OVERLAP_DAYS = 7


async def main() -> None:
    """입찰공고를 받아 저장하고 전체 기사를 다시 대조하는 진입점"""
    parser = argparse.ArgumentParser(description="나라장터 입찰공고를 수집하고 기사와 대조한다.")
    parser.add_argument("--since", type=date.fromisoformat, help="이 날짜부터 받는다(YYYY-MM-DD). 기본은 최근 7일")
    arguments = parser.parse_args()
    today = clock.today_kst()
    rows = await bids_service.fetch_notices(arguments.since or today - timedelta(days=_OVERLAP_DAYS - 1), today)
    async with postgres.transaction() as session:
        saved_count = await bids_service.save_notices(session, rows)
        matched_count = await bids_service.match_signals(session, await signals_service.list_match_inputs(session))
    sys.stdout.write(f"입찰공고 {len(rows)}건을 받아 {saved_count}건을 새로 저장했고, 기사 {matched_count}건을 대조했습니다.\n")
    return None


if __name__ == "__main__":
    asyncio.run(main())
