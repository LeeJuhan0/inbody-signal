import calendar
import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from app.cases import utils as cases_utils
from app.signals.enums import AnalysisStatus, Tier, TopicType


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
DUPLICATE_THRESHOLD = 0.6
DUPLICATE_WINDOW_DAYS = 30
_SPACES = re.compile(r"\s+")
_PLAIN_QUOTES = str.maketrans("‘’‚′“”„″", "''''\"\"\"\"")
_NULLABLE_TEXT = {"type": ["string", "null"]}
_EXTRACTION_PROPERTIES: dict[str, Any] = {
    "topic_type": {"type": "string", "enum": [topic_type.value for topic_type in TopicType]},
    "org_name": _NULLABLE_TEXT,
    "facility_type": {"anyOf": [{"type": "string", "enum": cases_utils.FACILITY_TYPES}, {"type": "null"}]},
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
        "facility_type": raw.get("facility_type") if raw.get("facility_type") in cases_utils.FACILITY_TYPES else None,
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
        case_id: sum(cases_utils.SIMILAR_CASE_WEIGHT * max(_dot(vector, other) for other in vectors) for vector in query.values())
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


def is_article_url(url: str) -> bool:
    """기사 넣기가 받는 형식의 주소인지"""
    return _ARTICLE_URL.fullmatch(url) is not None


def is_keyword_in_title(keyword: str, title: str) -> bool:
    """띄어쓰기를 무시하고 제목에 검색어가 있는지"""
    return "".join(keyword.split()) in "".join(title.split())


def is_stage_in_title(title: str) -> bool:
    """제목에 계획부터 개소까지의 단계 낱말이 있는지"""
    return any(is_keyword_in_title(word, title) for word in NEWS_STAGE_WORDS)
