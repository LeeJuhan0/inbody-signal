import re
from datetime import date

from app.bids.enums import BidTiming, ProcurementStatus

_FACILITY_WORDS = {
    "healingForest": r"치유의\s?숲|치유센터",
    "forestHealingCenter": "치유원",
    "healthLifeCenter": "건강생활지원",
    "fitnessCertCenter": "체력인증",
    "residentHealthCenter": "건강센터|다목적",
    "healthcareCenter": r"헬스케어|스마트\s?경로당",
    "publicHealthCenter": "보건소|보건지소",
    "welfareCenter": "복지관",
}
_RENAMED_ORGS = {"광주광역시": "전남광주통합특별시", "전라남도": "전남광주통합특별시"}
_GENERIC_WORDS = set(
    "조성 구축 개소 개관 준공 착공 건립 사업 센터 구입 구매 운영 장비 기자재 관련 예정 추진 시민 지역 건강 체력 측정".split()
)
_TITLE_WORD = re.compile(r"[가-힣A-Za-z]{3,}")
_MIN_ORG_CHARS = 4


def match_notices(
    org_name: str | None,
    facility_type: str | None,
    article_title: str,
    published_at: date,
    notices: list[tuple[str, date, str, str | None, str | None]],
) -> list[tuple[str, date, BidTiming, str]]:
    """기사와 기관이 같은 공고마다 시점과 같은 시설 근거"""
    if not org_name:
        return []

    return [
        (
            bid_notice_no,
            notice_date,
            BidTiming.BEFORE_PUBLISHED if notice_date < published_at else BidTiming.AFTER_PUBLISHED,
            facility_evidence(facility_type, org_name, article_title, notice_title),
        )
        for bid_notice_no, notice_date, notice_title, demand_org, notice_org in notices
        if is_same_org(org_name, demand_org, notice_org)
    ]


def summarize(matches: list[tuple[str, date, BidTiming, str]]) -> tuple[ProcurementStatus, date | None, str | None]:
    """대조 결과의 상태와 가장 이른 같은 시설 공고"""
    same_facility = sorted((notice_date, no) for no, notice_date, _, evidence in matches if evidence)
    first_date, first_no = same_facility[0] if same_facility else (None, None)

    if any(evidence and timing == BidTiming.BEFORE_PUBLISHED for _, _, timing, evidence in matches):
        return ProcurementStatus.ALREADY_ORDERED, first_date, first_no

    if same_facility:
        return ProcurementStatus.NOTICE_POSTED, first_date, first_no

    status = ProcurementStatus.OTHER_NOTICE_SAME_ORG if matches else ProcurementStatus.NOT_FOUND
    return status, None, None


def is_same_org(article_org: str, demand_org: str | None, notice_org: str | None) -> bool:
    """기사의 기관과 공고의 수요기관이나 공고기관이 같은지"""
    names = {_compact(article_org)} | {_compact(article_org.replace(old, new)) for old, new in _RENAMED_ORGS.items()}
    province = _compact(article_org.split()[0]) if " " in article_org else ""
    for org in filter(None, (_compact(demand_org), _compact(notice_org))):
        contained = len(org) >= _MIN_ORG_CHARS and org != province and org not in _RENAMED_ORGS.values()

        if any(name in org or (contained and org in name) for name in names):
            return True

    return False


def facility_evidence(facility_type: str | None, org_name: str, article_title: str, notice_title: str) -> str:
    """공고명에서 기사의 시설로 본 근거 단어, 없으면 빈 문자열"""
    found = re.search(_FACILITY_WORDS[facility_type], notice_title) if facility_type in _FACILITY_WORDS else None

    if found:
        return found.group()

    org = _compact(org_name)
    compact_title = _compact(notice_title)

    if org in compact_title:
        return org_name

    for word in _TITLE_WORD.findall(article_title):
        if word not in _GENERIC_WORDS and word not in org and word in compact_title:
            return word

    return ""


def _compact(text: str | None) -> str:
    """공백을 뺀 글자"""
    return "".join((text or "").split())
