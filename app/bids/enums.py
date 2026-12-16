from enum import StrEnum


class ProcurementStatus(StrEnum):
    """조달 대조 결과 네 가지"""

    ALREADY_ORDERED = "already_ordered"
    NOTICE_POSTED = "notice_posted"
    OTHER_NOTICE_SAME_ORG = "other_notice_same_org"
    NOT_FOUND = "not_found"


class BidTiming(StrEnum):
    """공고가 기사 발행일 이전인지 이후인지"""

    BEFORE_PUBLISHED = "before_published"
    AFTER_PUBLISHED = "after_published"
