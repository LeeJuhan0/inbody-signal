import calendar
import math
from datetime import date
from uuid import UUID


def add_months(day: date, months: int) -> date:
    """달 수를 더한 날짜, 말일 넘으면 말일"""
    year, month_index = divmod(day.year * 12 + day.month - 1 + months, 12)
    last_day = calendar.monthrange(year, month_index + 1)[1]
    return date(year, month_index + 1, min(day.day, last_day))


def feed_sort_key(open_date: date | None, published_at: date, signal_id: UUID) -> tuple[bool, date, int, UUID]:
    """개소일 가까운 순, 발행일 최신순, id"""
    return open_date is None, open_date or date.max, -published_at.toordinal(), signal_id


def total_pages(total_items: int, size: int) -> int:
    """전체 항목 수로 페이지 수 계산"""
    return math.ceil(total_items / size)
