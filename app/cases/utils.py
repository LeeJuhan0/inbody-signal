import random
from collections import Counter
from collections.abc import Mapping
from datetime import date
from typing import Any
from uuid import UUID

from app.bids.enums import ProcurementStatus
from app.signals.enums import CaseOutcome, EvalLabel, LoweredReason, NegReason, Tier, TopicType, WinnerType
from app.signals.enums import Tier, TopicType
from app.signals.enums import CaseOutcome, LoweredReason, Tier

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


_RESEARCH_LABELS = {"양성": EvalLabel.POSITIVE, "음성": EvalLabel.NEGATIVE, "무관": EvalLabel.IRRELEVANT}


_RESEARCH_NEG_REASONS = {
    "사후기사": NegReason.POST_OPENING,
    "발주없음": NegReason.NO_NOTICE,
    "품목불일치": NegReason.ITEM_MISMATCH,
}


_RESEARCH_TOPIC_TYPES = {
    "계획·조성": TopicType.PLANNING,
    "개소 알림": TopicType.OPENING,
    "운영·이용": TopicType.OPERATING,
    "기타": TopicType.OTHER,
}


_RESEARCH_FACILITY_TYPES = {
    "치유의숲": "healingForest",
    "산림치유원": "forestHealingCenter",
    "건강생활지원센터": "healthLifeCenter",
    "주민건강센터": "residentHealthCenter",
    "체력인증센터": "fitnessCertCenter",
    "보건소": "publicHealthCenter",
    "헬스케어센터": "healthcareCenter",
    "복지관": "welfareCenter",
    "병원": "hospital",
    "대학": "university",
}


def research_eval_values(row: Mapping[str, Any]) -> dict[str, Any]:
    """연구용 데이터셋 한 행을 평가 데이터 칸 값으로"""
    tier = row["predicted_tier"]
    lowered_reason = row["predicted_lowered_reason"]
    status = row["procurement_status"]
    return {
        "article_url": row["article_url"],
        "article_title": row["article_title"],
        "publisher": row["publisher"],
        "published_at": date.fromisoformat(row["published_at"]),
        "org_name": row["org_name"],
        "facility_type": _RESEARCH_FACILITY_TYPES.get(row["facility_type"], "other") if row["facility_type"] else None,
        "topic_type": _RESEARCH_TOPIC_TYPES.get(row["topic_type"]),
        "label": _RESEARCH_LABELS[row["label"]],
        "neg_reason": _RESEARCH_NEG_REASONS.get(row["neg_reason"]),
        "bid_notice_no": row["bid_notice_no"],
        "notice_date": date.fromisoformat(row["notice_date"]) if row["notice_date"] else None,
        "win_result": row["win_result"],
        "predicted_tier": Tier(tier) if tier else None,
        "predicted_lowered_reason": LoweredReason(lowered_reason) if lowered_reason else None,
        "procurement_status": ProcurementStatus(status) if status else None,
        "confirmed_at": date.fromisoformat(row["confirmed_at"]),
    }


_TEST_RATIO = 0.3


_NEIGHBOR_COUNT = 3


def evaluate_similarity(
    labels: Mapping[UUID, EvalLabel], scores: Mapping[tuple[UUID, UUID], float], run_count: int
) -> dict[str, float | int]:
    """무작위 분할을 되풀이한 3분류 평가의 평균"""
    runs = [_evaluate_split(labels, scores, seed) for seed in range(run_count)]
    averages: dict[str, float | int] = {
        name: sum(run[name] for run in runs) / run_count
        for name in ("accuracy", "positive_precision", "positive_recall", "irrelevant_recall")
    }
    return averages | {"n_train": runs[0]["n_train"], "n_test": runs[0]["n_test"]}


def _evaluate_split(
    labels: Mapping[UUID, EvalLabel], scores: Mapping[tuple[UUID, UUID], float], seed: int
) -> dict[str, float]:
    """라벨별 3할을 평가용으로 떼어 맞힌 비율 계산"""
    generator = random.Random(seed)
    train: list[UUID] = []
    test: list[UUID] = []
    for label in EvalLabel:
        case_ids = [case_id for case_id, case_label in labels.items() if case_label == label]
        generator.shuffle(case_ids)
        test_count = round(len(case_ids) * _TEST_RATIO)
        test += case_ids[:test_count]
        train += case_ids[test_count:]
    threshold = _irrelevant_threshold(train, labels, scores)
    confusion = Counter((labels[case_id], _predict(case_id, train, labels, scores, threshold)) for case_id in test)
    hit = confusion[EvalLabel.POSITIVE, EvalLabel.POSITIVE]
    return {
        "accuracy": sum(confusion[label, label] for label in EvalLabel) / len(test),
        "positive_precision": hit / max(1, sum(confusion[label, EvalLabel.POSITIVE] for label in EvalLabel)),
        "positive_recall": hit / max(1, sum(confusion[EvalLabel.POSITIVE, label] for label in EvalLabel)),
        "irrelevant_recall": confusion[EvalLabel.IRRELEVANT, EvalLabel.IRRELEVANT]
        / max(1, sum(confusion[EvalLabel.IRRELEVANT, label] for label in EvalLabel)),
        "n_train": len(train),
        "n_test": len(test),
    }


def _irrelevant_threshold(
    train: list[UUID], labels: Mapping[UUID, EvalLabel], scores: Mapping[tuple[UUID, UUID], float]
) -> float:
    """학습 사례끼리 본 무관 판정 기준 유사도"""
    best = {
        case_id: max(scores.get((case_id, other), 0.0) for other in train if other != case_id) for case_id in train
    }
    values = sorted(set(best.values()))
    candidates = [0.0] + [(low + high) / 2 for low, high in zip(values, values[1:], strict=False)]
    return max(
        candidates,
        key=lambda threshold: sum(
            (best[case_id] < threshold) == (labels[case_id] == EvalLabel.IRRELEVANT) for case_id in train
        ),
    )


def _predict(
    case_id: UUID,
    train: list[UUID],
    labels: Mapping[UUID, EvalLabel],
    scores: Mapping[tuple[UUID, UUID], float],
    threshold: float,
) -> EvalLabel:
    """가장 비슷한 3건의 유사도 가중 투표"""
    nearest = sorted(train, key=lambda other: -scores.get((case_id, other), 0.0))[:_NEIGHBOR_COUNT]

    if scores.get((case_id, nearest[0]), 0.0) < threshold:
        return EvalLabel.IRRELEVANT

    votes: Counter[EvalLabel] = Counter()
    for other in nearest:
        if labels[other] != EvalLabel.IRRELEVANT or threshold == 0.0:
            votes[labels[other]] += scores.get((case_id, other), 0.0)
    return votes.most_common(1)[0][0] if votes else EvalLabel.IRRELEVANT


EMPTY_CHUNK_NAMES = {
    "budget_amount": ("budgetAmount", "사업비가"),
    "budget_stage": ("budgetStage", "예산 단계가"),
    "need": ("need", "도입 필요성이"),
    "timeline": ("timeline", "일정이"),
}


SIMILAR_CASE_WEIGHT = 0.2
FACILITY_TYPES = [*_RESEARCH_FACILITY_TYPES.values(), "other"]


CHUNK_SLOTS = ("budget_amount", "budget_stage", "need", "timeline", "summary")
