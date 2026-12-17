import calendar
import math
from datetime import date
from uuid import UUID

from app.signals.enums import CaseOutcome, EvalLabel, NegReason, WinnerType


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


_NEGATIVE_OUTCOMES = {
    NegReason.POST_OPENING: CaseOutcome.POST_OPENING,
    NegReason.NO_NOTICE: CaseOutcome.NO_NOTICE,
    NegReason.ITEM_MISMATCH: CaseOutcome.ITEM_MISMATCH,
}
_WINNER_TYPES = {
    "인바디계열": WinnerType.INBODY,
    "타브랜드확정": WinnerType.OTHER_BRAND_CONFIRMED,
    "타업체_브랜드미상": WinnerType.OTHER_VENDOR_BRAND_UNKNOWN,
    "유찰": WinnerType.FAILED_BID,
}
OUTCOME_LABELS = {
    CaseOutcome.ORDERED: "발주됨",
    CaseOutcome.POST_OPENING: "사후 기사",
    CaseOutcome.NO_NOTICE: "공고 미확인",
    CaseOutcome.ITEM_MISMATCH: "품목 불일치",
    CaseOutcome.IRRELEVANT: "무관",
}


def case_outcome(label: EvalLabel, neg_reason: NegReason | None) -> CaseOutcome:
    """라벨과 음성 사유로 정한 사례의 결과"""
    if label == EvalLabel.POSITIVE:
        return CaseOutcome.ORDERED
    if label == EvalLabel.IRRELEVANT:
        return CaseOutcome.IRRELEVANT
    return _NEGATIVE_OUTCOMES.get(neg_reason, CaseOutcome.NO_NOTICE) if neg_reason else CaseOutcome.NO_NOTICE


def winner_type(win_result: str | None) -> WinnerType | None:
    """저장된 수주 결과 문자열의 응답 값"""
    return _WINNER_TYPES.get(win_result or "")


def lead_days(published_at: date, notice_date: date | None) -> int | None:
    """기사 발행에서 공고까지 걸린 날 수"""
    return (notice_date - published_at).days if notice_date else None


def find_highlights(body: str | None, slot_texts: dict[str, str]) -> list[tuple[str, int, int]]:
    """본문에서 칸별 문장이 놓인 위치, 요약 제외"""
    if not body:
        return []
    found = [(slot, body.find(text), text) for slot, text in slot_texts.items() if slot != "summary" and text]
    return sorted(((slot, start, start + len(text)) for slot, start, text in found if start >= 0), key=lambda h: h[1:])
