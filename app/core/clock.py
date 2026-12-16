from datetime import UTC, datetime


def now_utc() -> datetime:
    """현재 시각 UTC 시간대 포함"""
    return datetime.now(UTC)
