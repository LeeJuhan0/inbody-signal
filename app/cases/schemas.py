from datetime import date
from typing import Annotated
from uuid import UUID

from app.core.schemas import CamelModel, CamelValue
from app.feed.enums import CaseOutcome, WatchPointType, WinnerType


class HighlightOut(CamelModel):
    """본문에서 강조할 칸의 위치"""

    slot: str
    start: int
    end: int


class CaseResultOut(CamelModel):
    """사례의 공고와 수주 결과"""

    notice_no: str
    notice_title: str | None
    notice_date: date | None
    budget_krw: int | None
    winner_type: Annotated[WinnerType, CamelValue] | None


class CaseOut(CamelModel):
    """참고 사례 한 건의 본문과 결과"""

    case_id: UUID
    title: str
    publisher: str | None
    published_at: date
    org_name: str
    facility_type: str | None
    outcome: Annotated[CaseOutcome, CamelValue]
    article_url: str
    body: str | None
    highlights: list[HighlightOut]
    result: CaseResultOut | None
    notes: list[str]


class ChunksOut(CamelModel):
    """칸별 청크 문장, 없으면 null"""

    budget_amount: str | None
    budget_stage: str | None
    need: str | None
    timeline: str | None
    summary: str | None


class SignalChunksOut(CamelModel):
    """기사 한 건의 칸별 청크 문장"""

    signal_id: UUID
    chunks: ChunksOut


class PriceRangeOut(CamelModel):
    """시설 유형의 과거 공고 예산 범위"""

    facility_type: str
    min_krw: int
    max_krw: int
    case_count: int


class WatchPointOut(CamelModel):
    """유심히 볼 부분 한 줄"""

    type: Annotated[WatchPointType, CamelValue]
    slot: str | None
    message: str


class SimilarCaseOut(CamelModel):
    """참고 사례 한 건의 요약"""

    case_id: UUID
    title: str
    org_name: str
    published_at: date
    outcome: Annotated[CaseOutcome, CamelValue]
    notice_date: date | None
    lead_days: int | None
    budget_krw: int | None


class SimilarOut(CamelModel):
    """기사의 참고 사례와 유심히 볼 부분"""

    similar_cases: list[SimilarCaseOut]
    watch_points: list[WatchPointOut]
