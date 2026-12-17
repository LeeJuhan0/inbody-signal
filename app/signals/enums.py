from enum import StrEnum


class TopicType(StrEnum):
    """기사 주제 유형 계획 개소 운영 기타"""

    PLANNING = "planning"
    OPENING = "opening"
    OPERATING = "operating"
    OTHER = "other"


class AnalysisStatus(StrEnum):
    """기사 분석 진행 상태"""

    ANALYZING = "analyzing"
    DONE = "done"
    FAILED = "failed"


class Tier(StrEnum):
    """피드 단계 지금 연락 지켜보기 내려간 것"""

    NOW = "now"
    WATCH = "watch"
    LOWERED = "lowered"


class LoweredReason(StrEnum):
    """내려간 사유 무관 발주됨 개소 후"""

    IRRELEVANT = "irrelevant"
    ALREADY_ORDERED = "already_ordered"
    POST_OPENING = "post_opening"


class EvalLabel(StrEnum):
    """평가 데이터 정답 라벨"""

    POSITIVE = "positive"
    NEGATIVE = "negative"
    IRRELEVANT = "irrelevant"


class LabelSource(StrEnum):
    """정답 라벨의 출처 나라장터 확인 또는 영업 결과"""

    G2B_VERIFIED = "g2b_verified"
    DEAL_RESULT = "deal_result"


class NegReason(StrEnum):
    """평가 데이터 음성 사유"""

    POST_OPENING = "post_opening"
    NO_NOTICE = "no_notice"
    ITEM_MISMATCH = "item_mismatch"
