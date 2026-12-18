import argparse
import asyncio
import sys
from datetime import timedelta

from app import deps
from app.clients import postgres
from app.core import clock
from app.signals import service as signals_service

_DEFAULT_LIMIT = 30


async def main() -> None:
    """시설 유형 검색어로 뉴스를 모아 새 기사만 분석해 적재하는 진입점"""
    parser = argparse.ArgumentParser(description="네이버 뉴스 검색으로 기사를 수집하고 분석한다.")
    parser.add_argument("--limit", type=int, default=_DEFAULT_LIMIT, help="검색어 하나에서 받을 최신 기사 수(최대 100)")
    parser.add_argument("--minutes", type=int, help="지난 몇 분 안에 나온 기사만 받는다. 기본은 제한 없음")
    arguments = parser.parse_args()
    since = clock.now_utc() - timedelta(minutes=arguments.minutes) if arguments.minutes else None
    urls = await signals_service.search_news(arguments.limit, since)
    async with postgres.transaction() as session:
        new_urls = await signals_service.list_new_urls(session, urls)
    accepted_count = 0
    for url in new_urls:
        async with postgres.transaction() as session:
            accepted = await signals_service.collect_article(session, url)

        if accepted is not None:
            await deps.analyze_signal(*accepted)
            accepted_count += 1
    sys.stdout.write(f"기사 {len(urls)}건을 찾아 새 기사 {len(new_urls)}건 가운데 {accepted_count}건을 접수해 분석했습니다.\n")
    return None


if __name__ == "__main__":
    asyncio.run(main())
