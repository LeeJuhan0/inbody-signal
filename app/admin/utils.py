from app.admin.enums import RuleErrorType
from app.admin.models import EvalFact, RuleError
from app.bids.enums import ProcurementStatus
from app.feed.enums import EvalLabel, LoweredReason, Tier

LOW_SAMPLE_SIZE = 30
_FOUND_STATUSES = (ProcurementStatus.ALREADY_ORDERED, ProcurementStatus.NOTICE_POSTED)
_TIER_NAMES = {Tier.NOW: "지금 연락", Tier.WATCH: "지켜보기"}
_LOWERED_NAMES = {
    LoweredReason.IRRELEVANT: "무관",
    LoweredReason.ALREADY_ORDERED: "이미 발주됨",
    LoweredReason.POST_OPENING: "개소 후",
}
_STATUS_NAMES = {
    ProcurementStatus.ALREADY_ORDERED: "이미 발주됨",
    ProcurementStatus.NOTICE_POSTED: "공고 게시됨",
    ProcurementStatus.OTHER_NOTICE_SAME_ORG: "같은 기관의 다른 공고",
    ProcurementStatus.NOT_FOUND: "입찰공고 미확인",
}
_MISSED_REASONS = {
    LoweredReason.IRRELEVANT: "주제 유형이 기타로 분류됐다. 실제로는 발주가 확인된 기사다.",
    LoweredReason.ALREADY_ORDERED: "발주 이력 확인이 이미 발주됨으로 봤다. 실제로는 기사 뒤에 발주가 확인됐다.",
    LoweredReason.POST_OPENING: "개소 후 기사로 봤다. 실제로는 발주가 확인된 기사다.",
}
_ERROR_ORDER = list(RuleErrorType)


def ratio(count: int, total: int) -> float | None:
    """분자 나누기 분모, 분모가 0이면 값 없음"""
    return round(count / total, 3) if total else None


def find_rule_errors(facts: list[EvalFact]) -> list[RuleError]:
    """오판 유형, 발행일 최신순으로 늘어놓은 규칙 오판"""
    errors = [error for fact in facts for error in _errors_of(fact)]
    return sorted(
        errors,
        key=lambda error: (_ERROR_ORDER.index(error.error_type), -error.fact.published_at.toordinal(), error.fact.case_id),
    )


def _errors_of(fact: EvalFact) -> list[RuleError]:
    """기사 한 건이 걸린 오판 유형들"""
    errors = []
    status_name = _STATUS_NAMES.get(fact.procurement_status, "대조 안 함") if fact.procurement_status else "대조 안 함"

    if fact.label == EvalLabel.POSITIVE and fact.is_lowered:
        lowered_reason = fact.predicted_lowered_reason
        errors.append(
            RuleError(
                RuleErrorType.MISSED_PRE_ARTICLE,
                fact,
                "내려가지 않음(지금 연락 또는 지켜보기)",
                f"내려감: {_LOWERED_NAMES[lowered_reason]}" if lowered_reason else "내려감",
                _MISSED_REASONS[lowered_reason] if lowered_reason else "규칙이 내려 보냈다. 실제로는 발주가 확인된 기사다.",
            )
        )

    if fact.should_be_lowered and fact.predicted_tier in _TIER_NAMES:
        reason = (
            "무관한 기사인데 주제 유형이 기타로 분류되지 않았다."
            if fact.label == EvalLabel.IRRELEVANT
            else "사후 기사인데 규칙이 내려 보내지 않았다."
        )
        errors.append(
            RuleError(
                RuleErrorType.WRONGLY_KEPT, fact, "내려감", f"내려가지 않음: {_TIER_NAMES[fact.predicted_tier]}", reason
            )
        )

    if fact.label == EvalLabel.POSITIVE and fact.procurement_status not in _FOUND_STATUSES:
        errors.append(
            RuleError(
                RuleErrorType.PROCUREMENT_MISS,
                fact,
                "발주 이력 확인: 공고 게시됨 또는 이미 발주됨",
                f"발주 이력 확인: {status_name}",
                "양성인데 같은 시설의 공고를 찾지 못했다.",
            )
        )

    if fact.is_post_opening and fact.procurement_status != ProcurementStatus.ALREADY_ORDERED:
        errors.append(
            RuleError(
                RuleErrorType.PROCUREMENT_MISS,
                fact,
                "발주 이력 확인: 이미 발주됨",
                f"발주 이력 확인: {status_name}",
                "사후 기사인데 발행일 이전의 같은 시설 공고를 찾지 못했다.",
            )
        )
    return errors
