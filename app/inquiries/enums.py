from enum import StrEnum


class InquiryType(StrEnum):
    """문의 유형 오류 제안 기타"""

    BUG = "bug"
    SUGGESTION = "suggestion"
    OTHER = "other"


class InquiryStatus(StrEnum):
    """문의 처리 상태"""

    OPEN = "open"
    ANSWERED = "answered"
