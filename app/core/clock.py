from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

_SERVICE_TIMEZONE = ZoneInfo("Asia/Seoul")


def now_utc() -> datetime:
    """현재 시각 UTC 시간대 포함"""
    return datetime.now(UTC)


def today_kst() -> date:
    """한국 시간 기준 오늘 날짜"""
    return datetime.now(_SERVICE_TIMEZONE).date()
