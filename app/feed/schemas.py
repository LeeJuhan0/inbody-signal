from datetime import date
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.core.schemas import CamelModel, CamelValue, ListData
from app.feed.enums import AnalysisStatus, LoweredReason, Tier, TopicType


class TierCountsOut(CamelModel):
    """탭별 기사 건수"""

    now: int
    watch: int
    lowered: int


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


class ArticleDepartmentOut(CamelModel):
    """기사 문장에서 읽은 담당 부서와 근거"""

    name: str
    evidence: str | None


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
    organization_id: UUID | None
    article_department: ArticleDepartmentOut | None
    my_marks: MarksOut
    article_url: str
    duplicates: list[DuplicateOut]
    overridden: bool


class FeedData(ListData[SignalCardOut]):
    """피드 목록 탭별 건수와 카드"""

    counts: TierCountsOut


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
    name: str
    phone: str | None


class SignalDetailOut(SignalCardOut):
    """펼친 카드, 근거와 참고 사례 포함"""

    evidence_sentence: str | None
    keywords: list[str]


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


class CollectRequest(CamelModel):
    """수집한 기사 주소 하나"""

    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^https?://\S+$")]


class NewUrlsData(CamelModel):
    """아직 저장하지 않은 기사 주소 묶음"""

    urls: Annotated[list[str], Field(max_length=600)]


class CollectedOut(CamelModel):
    """접수한 수집 기사, 접수하지 않았으면 signalId 가 null"""

    signal_id: UUID | None
    title: str | None = None
    body: str | None = None
    published_at: date | None = None
    published_at_known: bool = False


class CollectedAnalysisRequest(CamelModel):
    """적재 람다가 낸 모델 출력과 청크 임베딩"""

    raw: dict[str, Any]
    vectors: Annotated[list[Annotated[list[float], Field(min_length=1024, max_length=1024)]], Field(max_length=5)]
    published_at_known: bool
    latency_ms: Annotated[int, Field(ge=0)]


class CollectedFailureRequest(CamelModel):
    """적재 람다가 알리는 분석 실패 사유"""

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
