import calendar
import math
import random
import re
from collections import Counter
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from app.bids.enums import ProcurementStatus
from app.signals.enums import AnalysisStatus, CaseOutcome, EvalLabel, LoweredReason, NegReason, Tier, TopicType, WinnerType


def add_months(day: date, months: int) -> date:
    """달 수를 더한 날짜, 말일 넘으면 말일"""
    year, month_index = divmod(day.year * 12 + day.month - 1 + months, 12)
    last_day = calendar.monthrange(year, month_index + 1)[1]
    return date(year, month_index + 1, min(day.day, last_day))


def feed_sort_key(open_date: date | None, published_at: date, signal_id: UUID) -> tuple[bool, date, int, UUID]:
    """개소일 가까운 순, 발행일 최신순, id"""
    return open_date is None, open_date or date.max, -published_at.toordinal(), signal_id


def representative_key(
    is_overridden: bool, has_owner: bool, tier: Tier, sort_key: tuple[bool, date, int, UUID]
) -> tuple[bool, bool, int, tuple[bool, date, int, UUID]]:
    """묶음 대표 순서, 사람이 정한 기사 먼저"""
    return (not is_overridden, not has_owner, list(Tier).index(tier), sort_key)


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


CHUNK_SLOTS = ("budget_amount", "budget_stage", "need", "timeline", "summary")
ANALYSIS_STALE_MINUTES = 5
NEWS_KEYWORDS = ("치유의 숲", "산림치유원", "건강생활지원센터", "주민건강센터", "체력인증센터", "헬스케어센터")
NEWS_STAGE_WORDS = (
    "계획",
    "추진",
    "공모",
    "선정",
    "유치",
    "예산",
    "국비",
    "확보",
    "설계",
    "조성",
    "건립",
    "신축",
    "착공",
    "첫 삽",
    "본격화",
    "들어선다",
    "준공",
    "개소",
    "개관",
    "문 열",
    "시범",
)
_ARTICLE_URL = re.compile(r"https?://\S{1,990}")
SIMILAR_CASE_WEIGHT = 0.2
DUPLICATE_THRESHOLD = 0.6
DUPLICATE_WINDOW_DAYS = 30
_TEST_RATIO = 0.3
_NEIGHBOR_COUNT = 3
_SPACES = re.compile(r"\s+")
_PLAIN_QUOTES = str.maketrans("‘’‚′“”„″", "''''\"\"\"\"")
_FACILITY_TYPES = [*_RESEARCH_FACILITY_TYPES.values(), "other"]
_NULLABLE_TEXT = {"type": ["string", "null"]}
_EXTRACTION_PROPERTIES: dict[str, Any] = {
    "topic_type": {"type": "string", "enum": [topic_type.value for topic_type in TopicType]},
    "org_name": _NULLABLE_TEXT,
    "facility_type": {"anyOf": [{"type": "string", "enum": _FACILITY_TYPES}, {"type": "null"}]},
    "evidence_sentence": _NULLABLE_TEXT,
    "keywords": {"type": "array", "items": {"type": "string"}},
    "budget_amount_sentence": _NULLABLE_TEXT,
    "budget_stage_sentence": _NULLABLE_TEXT,
    "need_sentence": _NULLABLE_TEXT,
    "timeline_sentence": _NULLABLE_TEXT,
    "summary": {"type": "string"},
    "budget_stage": {"anyOf": [{"type": "integer", "enum": [0, 1, 2, 3]}, {"type": "null"}]},
    "budget_amount_krw": {"type": ["integer", "null"]},
    "expected_open_text": _NULLABLE_TEXT,
    "expected_open_date": _NULLABLE_TEXT,
    "dept_name": _NULLABLE_TEXT,
    "dept_evidence": _NULLABLE_TEXT,
    "published_at": _NULLABLE_TEXT,
}
EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": _EXTRACTION_PROPERTIES,
    "required": list(_EXTRACTION_PROPERTIES),
    "additionalProperties": False,
}
EXTRACTION_SYSTEM = """공공기관의 건강·체력 시설 기사에서 영업 담당자가 볼 값을 뽑는다.
기사에 없는 값은 null 로 둔다. 추측하거나 지어내지 않는다.

문장 칸(evidence_sentence, budget_amount_sentence, budget_stage_sentence, need_sentence, timeline_sentence, dept_evidence)은
기사 본문의 한 문장을 글자 그대로 옮긴다. 고쳐 쓰거나 두 문장을 잇지 않는다.
- budget_amount_sentence: 사업비 금액이 적힌 문장
- budget_stage_sentence: 예산이 계획, 신청, 확보 중 어느 상태인지 보여 주는 문장
- need_sentence: 건강, 체력, 측정 기능이 드러난 문장
- timeline_sentence: 착공, 준공, 개소 시기가 적힌 문장
- evidence_sentence: 주제 유형을 그렇게 판단한 근거 문장
- dept_evidence: 사업을 맡은 부서가 드러난 문장. dept_name 은 그 부서 이름

summary 는 기사 내용을 2문장으로 새로 쓴다.
topic_type
- planning: 시설을 짓거나 고칠 계획, 공모 선정, 예산 확보, 착공처럼 아직 문을 열기 전
- opening: 준공, 개소, 개관을 알리는 기사
- operating: 이미 운영 중인 시설의 프로그램, 이용 실적, 행사
- other: 사람의 건강·체력을 재거나 관리하는 시설과 관계없는 기사
org_name: 시설을 만드는 수요 기관. 광역과 기초를 함께 적는다(예: 강원특별자치도 횡성군).
facility_type: healingForest 치유의숲, forestHealingCenter 산림치유원, healthLifeCenter 건강생활지원센터,
residentHealthCenter 주민건강센터, fitnessCertCenter 체력인증센터, publicHealthCenter 보건소,
healthcareCenter 헬스케어센터, welfareCenter 복지관, hospital 병원, university 대학, 그 밖은 other.
keywords: 기사를 대표하는 낱말 3~6개.
budget_stage: 0 예산 언급 없음, 1 계획·추진, 2 편성·공모 신청, 3 확보·확정.
budget_amount_krw: 기사에 적힌 총사업비를 원 단위 정수로. 장비 예산이 아니라 사업비다.
expected_open_text: 개소·준공 시기의 원문 표현. expected_open_date: 그 시기를 발행일 기준으로 YYYY-MM-DD 로.
달만 있으면 그 달 말일, 상반기는 6월 30일, 하반기와 연도만 있으면 12월 31일로 적는다.
published_at: 본문에 적힌 기사 발행일(YYYY-MM-DD). 없으면 null."""


def extraction_input(title: str, body: str, published_at: date | None) -> str:
    """추출 모델에 보낼 기사 글"""
    return f"발행일: {published_at.isoformat() if published_at else '모름'}\n제목: {title}\n\n{body}"


def clean_extraction(raw: Mapping[str, Any], body: str) -> tuple[dict[str, Any], dict[str, str], date | None]:
    """모델 출력을 분석 칸 값, 칸별 청크, 발행일로 정리"""
    sentences = {
        key: _verbatim(raw.get(key), body)
        for key in ("evidence_sentence", "budget_amount_sentence", "budget_stage_sentence", "need_sentence")
    }
    timeline = _verbatim(raw.get("timeline_sentence"), body)
    dept_evidence = _verbatim(raw.get("dept_evidence"), body)
    open_date = _iso_date(raw.get("expected_open_date"))
    values = {
        "org_name": _text(raw.get("org_name"), 100),
        "facility_type": raw.get("facility_type") if raw.get("facility_type") in _FACILITY_TYPES else None,
        "topic_type": TopicType(raw["topic_type"]),
        "evidence_sentence": sentences["evidence_sentence"],
        "keywords": [str(keyword)[:30] for keyword in raw.get("keywords") or []][:6],
        "expected_open_text": _text(raw.get("expected_open_text"), 100) if open_date else None,
        "expected_open_date": open_date,
        "budget_stage": raw.get("budget_stage") if raw.get("budget_stage") in (0, 1, 2, 3) else None,
        "budget_amount_krw": raw.get("budget_amount_krw") if isinstance(raw.get("budget_amount_krw"), int) else None,
        "dept_name": _text(raw.get("dept_name"), 100) if dept_evidence else None,
        "dept_evidence": dept_evidence,
    }
    chunks = {
        "budget_amount": sentences["budget_amount_sentence"],
        "budget_stage": sentences["budget_stage_sentence"],
        "need": sentences["need_sentence"],
        "timeline": timeline,
        "summary": _text(raw.get("summary"), 1000),
    }
    return values, {slot: text for slot, text in chunks.items() if text}, _iso_date(raw.get("published_at"))


def rank_similar_cases(
    query: Mapping[str, list[float]], candidates: Mapping[UUID, list[list[float]]], limit: int
) -> list[UUID]:
    """칸별 최대 코사인의 균등 가중 합이 큰 사례 순"""
    scores = {
        case_id: sum(SIMILAR_CASE_WEIGHT * max(_dot(vector, other) for other in vectors) for vector in query.values())
        for case_id, vectors in candidates.items()
        if vectors
    }
    return sorted(scores, key=lambda case_id: (-scores[case_id], case_id))[:limit]


def nearest_duplicate(query: list[list[float]], candidates: Mapping[UUID, list[list[float]]]) -> UUID | None:
    """중복 기준을 넘는 가장 비슷한 기사"""
    scores = {
        signal_id: _mutual_similarity(query, vectors) for signal_id, vectors in candidates.items() if query and vectors
    }
    best = max(scores, key=lambda signal_id: (scores[signal_id], signal_id), default=None)
    return best if best is not None and scores[best] >= DUPLICATE_THRESHOLD else None


def _mutual_similarity(left: list[list[float]], right: list[list[float]]) -> float:
    """양방향 칸별 최대 코사인 평균 가운데 큰 값"""
    dots = [[_dot(vector, other) for other in right] for vector in left]
    forward = sum(max(row) for row in dots) / len(left)
    backward = sum(max(column) for column in zip(*dots, strict=True)) / len(right)
    return max(forward, backward)


def _dot(left: list[float], right: list[float]) -> float:
    """정규화한 두 벡터의 코사인 유사도"""
    return sum(a * b for a, b in zip(left, right, strict=True))


def _verbatim(sentence: object, body: str) -> str | None:
    """공백과 따옴표 모양만 다른 본문 속 문장 그대로"""
    if not isinstance(sentence, str) or not sentence.strip():
        return None

    positions = [index for index, char in enumerate(body) if not char.isspace()]
    compact_body = "".join(body[index] for index in positions).translate(_PLAIN_QUOTES)
    compact_sentence = _SPACES.sub("", sentence).translate(_PLAIN_QUOTES)
    found = compact_body.find(compact_sentence)

    if found < 0:
        return None

    return body[positions[found] : positions[found + len(compact_sentence) - 1] + 1]


def _text(value: object, max_length: int) -> str | None:
    """빈 값은 None, 길면 자른 문자열"""
    return value.strip()[:max_length] or None if isinstance(value, str) else None


def _iso_date(value: object) -> date | None:
    """YYYY-MM-DD 문자열을 날짜로, 아니면 None"""
    try:
        return date.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        return None


def is_reanalyzable(status: AnalysisStatus, updated_at: datetime, now: datetime) -> bool:
    """실패했거나 분석이 멈춘 기사인지"""
    stale = now - updated_at > timedelta(minutes=ANALYSIS_STALE_MINUTES)
    return status == AnalysisStatus.FAILED or (status == AnalysisStatus.ANALYZING and stale)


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


def is_article_url(url: str) -> bool:
    """기사 넣기가 받는 형식의 주소인지"""
    return _ARTICLE_URL.fullmatch(url) is not None


def is_keyword_in_title(keyword: str, title: str) -> bool:
    """띄어쓰기를 무시하고 제목에 검색어가 있는지"""
    return "".join(keyword.split()) in "".join(title.split())


def is_stage_in_title(title: str) -> bool:
    """제목에 계획부터 개소까지의 단계 낱말이 있는지"""
    return any(is_keyword_in_title(word, title) for word in NEWS_STAGE_WORDS)
