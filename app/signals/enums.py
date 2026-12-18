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
    """피드 단계 지금 연락 지켜보기 보류"""

    NOW = "now"
    WATCH = "watch"
    LOWERED = "lowered"


class LoweredReason(StrEnum):
    """보류 사유 무관 발주됨 개소 후 담당자 보류"""

    IRRELEVANT = "irrelevant"
    ALREADY_ORDERED = "already_ordered"
    POST_OPENING = "post_opening"
    HELD = "held"


class ClusterAction(StrEnum):
    """묶음이 바뀐 경로 자동 묶기 사람이 묶기 사람이 빼기"""

    AUTO = "auto"
    MERGE = "merge"
    SPLIT = "split"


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


class CaseOutcome(StrEnum):
    """참고 사례의 결과 다섯 가지"""

    ORDERED = "ordered"
    POST_OPENING = "post_opening"
    NO_NOTICE = "no_notice"
    ITEM_MISMATCH = "item_mismatch"
    IRRELEVANT = "irrelevant"


class WinnerType(StrEnum):
    """공고의 수주 결과 네 가지"""

    INBODY = "inbody"
    OTHER_BRAND_CONFIRMED = "other_brand_confirmed"
    OTHER_VENDOR_BRAND_UNKNOWN = "other_vendor_brand_unknown"
    FAILED_BID = "failed_bid"


class WatchPointType(StrEnum):
    """유심히 볼 부분의 종류"""

    EMPTY_CHUNK = "empty_chunk"
    NEGATIVE_NEIGHBOR = "negative_neighbor"
    IRRELEVANT = "irrelevant"
