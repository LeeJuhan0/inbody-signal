from datetime import date
from typing import Annotated
from uuid import UUID

from app.core.schemas import CamelModel, CamelValue
from app.signals.enums import CaseOutcome, WinnerType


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
