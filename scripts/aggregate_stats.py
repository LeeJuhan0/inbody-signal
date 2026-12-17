import argparse
import sys

from app.admin import service
from app.clients import postgres


def main() -> None:
    """일별 통계 집계 명령줄 진입점"""
    parser = argparse.ArgumentParser(description="오늘까지 최근 며칠의 일별 통계를 다시 계산해 덮어쓴다.")
    parser.add_argument("--days", type=int, default=7, help="다시 계산할 날 수 (기본 7)")
    arguments = parser.parse_args()
    with postgres.transaction() as session:
        days = service.aggregate_stats(session, arguments.days)
    sys.stdout.write(f"최근 {days}일의 통계를 다시 계산했습니다.\n")
    return None


if __name__ == "__main__":
    main()
