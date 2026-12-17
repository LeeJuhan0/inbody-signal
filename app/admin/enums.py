from enum import StrEnum


class RuleErrorType(StrEnum):
    """규칙이 틀린 방식 세 가지"""

    MISSED_PRE_ARTICLE = "missed_pre_article"
    WRONGLY_KEPT = "wrongly_kept"
    PROCUREMENT_MISS = "procurement_miss"
