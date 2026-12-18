from collections.abc import Mapping
from datetime import date
from typing import Annotated, Self
from uuid import UUID

from app.bids.models import BidNotice
from app.cases.models import SignalEval
from app.core.schemas import CamelModel, CamelValue
from app.feed.enums import CaseOutcome, WatchPointType, WinnerType


class HighlightOut(CamelModel):
    """본문에서 강조할 칸의 위치"""

    slot: str
    start: int
    end: int

    @classmethod
    def of(cls, slot: str, start: int, end: int) -> Self:
        """칸 이름과 시작, 끝 위치로 조립"""
        return cls(slot=slot, start=start, end=end)


class CaseResultOut(CamelModel):
    """사례의 공고와 수주 결과"""

    notice_no: str
    notice_title: str | None
    notice_date: date | None
    budget_krw: int | None
    winner_type: Annotated[WinnerType, CamelValue] | None

    @classmethod
    def of(cls, signal_eval: SignalEval, notice: BidNotice | None, winner_type: WinnerType | None) -> Self:
        """평가 행과 공고, 수주 유형으로 조립"""
        return cls(
            notice_no=signal_eval.bid_notice_no,
            notice_title=notice.title if notice else None,
            notice_date=signal_eval.notice_date,
            budget_krw=notice.budget_krw if notice else None,
            winner_type=winner_type,
        )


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

    @classmethod
    def of(
        cls,
        signal_eval: SignalEval,
        publisher: str | None,
        outcome: CaseOutcome,
        body: str | None,
        highlights: list[HighlightOut],
        result: CaseResultOut | None,
        notes: list[str],
    ) -> Self:
        """평가 행과 본문, 강조 위치, 결과로 조립"""
        return cls(
            case_id=signal_eval.id,
            title=signal_eval.article_title,
            publisher=publisher,
            published_at=signal_eval.published_at,
            org_name=signal_eval.org_name,
            facility_type=signal_eval.facility_type,
            outcome=outcome,
            article_url=signal_eval.article_url,
            body=body,
            highlights=highlights,
            result=result,
            notes=notes,
        )


class ChunksOut(CamelModel):
    """칸별 청크 문장, 없으면 null"""

    budget_amount: str | None
    budget_stage: str | None
    need: str | None
    timeline: str | None
    summary: str | None

    @classmethod
    def of(cls, slot_texts: Mapping[str, str]) -> Self:
        """칸별 문장으로 조립, 없는 칸은 null"""
        return cls(**{slot: slot_texts.get(slot) for slot in cls.model_fields})


class SignalChunksOut(CamelModel):
    """기사 한 건의 칸별 청크 문장"""

    signal_id: UUID
    chunks: ChunksOut

    @classmethod
    def of(cls, signal_id: UUID, slot_texts: Mapping[str, str]) -> Self:
        """기사 id와 칸별 문장으로 조립"""
        return cls(signal_id=signal_id, chunks=ChunksOut.of(slot_texts))


class PriceRangeOut(CamelModel):
    """시설 유형의 과거 공고 예산 범위"""

    facility_type: str
    min_krw: int
    max_krw: int
    case_count: int

    @classmethod
    def of(cls, facility_type: str, min_krw: int, max_krw: int, case_count: int) -> Self:
        """시설 유형과 금액 범위, 사례 수로 조립"""
        return cls(facility_type=facility_type, min_krw=min_krw, max_krw=max_krw, case_count=case_count)


class WatchPointOut(CamelModel):
    """유심히 볼 부분 한 줄"""

    type: Annotated[WatchPointType, CamelValue]
    slot: str | None
    message: str

    @classmethod
    def of(cls, type: WatchPointType, slot: str | None, message: str) -> Self:
        """종류와 칸 이름, 안내 문장으로 조립"""
        return cls(type=type, slot=slot, message=message)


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

    @classmethod
    def of(cls, signal_eval: SignalEval, notice: BidNotice | None, outcome: CaseOutcome, lead_days: int | None) -> Self:
        """평가 행과 공고, 결과, 걸린 날 수로 조립"""
        return cls(
            case_id=signal_eval.id,
            title=signal_eval.article_title,
            org_name=signal_eval.org_name,
            published_at=signal_eval.published_at,
            outcome=outcome,
            notice_date=signal_eval.notice_date,
            lead_days=lead_days,
            budget_krw=notice.budget_krw if notice else None,
        )


class SimilarOut(CamelModel):
    """기사의 참고 사례와 유심히 볼 부분"""

    similar_cases: list[SimilarCaseOut]
    watch_points: list[WatchPointOut]

    @classmethod
    def of(cls, similar_cases: list[SimilarCaseOut], watch_points: list[WatchPointOut]) -> Self:
        """참고 사례와 유심히 볼 부분으로 조립"""
        return cls(similar_cases=similar_cases, watch_points=watch_points)
