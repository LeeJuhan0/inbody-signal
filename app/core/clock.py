from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

_SERVICE_TIMEZONE = ZoneInfo("Asia/Seoul")


def now_utc() -> datetime:
    """현재 시각 UTC 시간대 포함"""
    return datetime.now(UTC)


def today_kst() -> date:
    """한국 시간 기준 오늘 날짜"""
    return datetime.now(_SERVICE_TIMEZONE).date()


def kst_day_start(day: date) -> datetime:
    """한국 시간 그 날짜의 0시"""
    return datetime.combine(day, time.min, tzinfo=_SERVICE_TIMEZONE)


def kst_date(moment: datetime) -> date:
    """시각이 속한 한국 시간 날짜"""
    return moment.astimezone(_SERVICE_TIMEZONE).date()
