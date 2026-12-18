from datetime import date, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import StringConstraints, model_validator

from app.bids.enums import ProcurementStatus
from app.core.schemas import CamelModel, CamelValue, ListData, UserRefOut
from app.signals.enums import AnalysisStatus, CaseOutcome, LoweredReason, Tier, TopicType, WatchPointType, WinnerType


class TierCountsOut(CamelModel):
    """탭별 기사 건수"""

    now: int
    watch: int
    lowered: int


class ChunksOut(CamelModel):
    """기사 원문에서 뽑은 칸별 문장"""

    budget_amount: str | None
    budget_stage: str | None
    need: str | None
    timeline: str | None
    summary: str | None


class ProcurementOut(CamelModel):
    """조달 대조 결과와 가장 이른 공고"""

    status: Annotated[ProcurementStatus, CamelValue]
    first_notice_date: date | None
    notice_title: str | None
    notice_url: str | None
    org_notice_count: int


class DepartmentOut(CamelModel):
    """담당 부서와 그 근거"""

    name: str | None
    source: Literal["userInput", "article", "pastNotice", "unknown"]
    evidence: str | None
    phone: str | None
    source_url: str | None


class PriceRangeOut(CamelModel):
    """같은 시설 유형 과거 공고 금액 범위"""

    min_krw: int
    max_krw: int
    case_count: int


class MarksOut(CamelModel):
    """내 관심과 저장 표시"""

    liked: bool
    saved: bool


class DuplicateOut(CamelModel):
    """같은 묶음에 든 다른 기사 한 건"""

    signal_id: UUID
    title: str
    publisher: str | None
    published_at: date


class ClusterOut(CamelModel):
    """묶거나 뺀 뒤 기사의 묶음"""

    signal_id: UUID
    duplicates: list[DuplicateOut]


class ClusterRequest(CamelModel):
    """묶음을 합칠 상대 기사"""

    target_signal_id: UUID


class SignalCardOut(CamelModel):
    """피드의 기사 카드 한 장"""

    id: UUID
    title: str
    publisher: str | None
    published_at: date
    org_name: str | None
    facility_type: str | None
    topic_type: TopicType | None
    tier: Tier
    tier_reason: str
    lowered_reason: Annotated[LoweredReason, CamelValue] | None
    expected_open_date: date | None
    expected_open_text: str | None
    budget_stage: int | None
    budget_amount_krw: int | None
    days_until_open: int | None
    chunks: ChunksOut
    procurement: ProcurementOut
    department: DepartmentOut
    price_range: PriceRangeOut | None
    owner: UserRefOut | None
    comment_count: int
    my_marks: MarksOut
    article_url: str
    duplicates: list[DuplicateOut]
    overridden: bool


class FeedData(ListData[SignalCardOut]):
    """피드 목록 탭별 건수와 카드"""

    counts: TierCountsOut


class CommentRequest(CamelModel):
    """댓글 등록 요청"""

    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class CommentOut(CamelModel):
    """댓글 한 개와 내 것 여부"""

    comment_id: UUID
    author: UserRefOut
    content: str
    created_at: datetime
    mine: bool


class RestoreOut(CamelModel):
    """되돌린 뒤 다시 판정한 단계"""

    signal_id: UUID
    tier: Tier
    tier_reason: str
    lowered_reason: Annotated[LoweredReason, CamelValue] | None


class DepartmentRequest(CamelModel):
    """담당자가 확인한 부서 이름과 대표 번호"""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    phone: Annotated[str, StringConstraints(pattern=r"^[0-9-]{1,20}$")] | None = None


class DepartmentUpdateOut(CamelModel):
    """고쳐 적은 뒤 카드에 보일 부서"""

    signal_id: UUID
    department: DepartmentOut


class WatchPointOut(CamelModel):
    """카드에서 유심히 볼 부분 한 건"""

    type: Annotated[WatchPointType, CamelValue]
    slot: str | None
    message: str


class SimilarCaseOut(CamelModel):
    """카드에 붙는 참고 사례 한 건"""

    case_id: UUID
    title: str
    org_name: str
    published_at: date
    outcome: Annotated[CaseOutcome, CamelValue]
    notice_date: date | None
    lead_days: int | None
    budget_krw: int | None


class SignalDetailOut(SignalCardOut):
    """펼친 카드, 근거와 참고 사례 포함"""

    evidence_sentence: str | None
    keywords: list[str]
    watch_points: list[WatchPointOut]
    similar_cases: list[SimilarCaseOut]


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


class SignalSubmitRequest(CamelModel):
    """기사 넣기 요청, 주소와 선택 입력"""

    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^https?://\S+$")]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)] | None = None
    body: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50000)] | None = None

    @model_validator(mode="after")
    def _check_direct_input(self) -> Self:
        """제목과 본문이 함께 왔는지 확인"""
        if (self.title is None) != (self.body is None):
            raise ValueError("title 과 body 는 함께 보내야 합니다")

        return self


class SignalSubmitOut(CamelModel):
    """접수된 기사와 분석 상태"""

    signal_id: UUID
    status: AnalysisStatus


class AnalysisErrorOut(CamelModel):
    """분석 실패 사유"""

    code: Literal["ANALYSIS_FAILED"] = "ANALYSIS_FAILED"
    message: str = "분석에 실패했습니다. 다시 시도해 주세요."


class AnalysisOut(CamelModel):
    """기사 넣기의 진행 상태와 끝난 카드"""

    signal_id: UUID
    status: AnalysisStatus
    signal: SignalDetailOut | None
    error: AnalysisErrorOut | None
