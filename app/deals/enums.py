from enum import StrEnum


class DealStage(StrEnum):
    """영업 단계 여섯 가지"""

    ASSIGNED = "assigned"
    CONTACTED = "contacted"
    MEETING = "meeting"
    QUOTED = "quoted"
    AWAITING_ORDER = "awaiting_order"
    CLOSED = "closed"


class OrgPurchased(StrEnum):
    """기관의 실제 구매 여부"""

    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


class PurchaseRoute(StrEnum):
    """기관이 구매한 경로"""

    BID = "bid"
    PRIVATE_CONTRACT = "private_contract"
    MALL = "mall"
    NONE = "none"
    UNKNOWN = "unknown"
