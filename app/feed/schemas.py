from datetime import date
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.core.schemas import CamelModel, CamelValue, ListData, PageOut
from app.feed.enums import AnalysisStatus, LoweredReason, Tier, TopicType
from app.feed.models import Signal, SignalMark, TierJudgment


class TierCountsOut(CamelModel):
    """탭별 기사 건수"""

    now: int
    watch: int
    lowered: int

    @classmethod
    def of(cls, now: int, watch: int, lowered: int) -> Self:
        """탭별 건수로 조립"""
        return cls(now=now, watch=watch, lowered=lowered)


class MarksOut(CamelModel):
    """내 관심과 저장 표시"""

    liked: bool
    saved: bool

    @classmethod
    def of(cls, mark: SignalMark | None) -> Self:
        """내 표시로 조립, 없으면 둘 다 꺼짐"""
        return cls(liked=mark.liked if mark else False, saved=mark.saved if mark else False)


class DuplicateOut(CamelModel):
    """같은 묶음에 든 다른 기사 한 건"""

    signal_id: UUID
    title: str
    publisher: str | None
    published_at: date

    @classmethod
    def of(cls, signal: Signal) -> Self:
        """묶음에 든 기사 한 건으로 조립"""
        return cls(signal_id=signal.id, title=signal.title, publisher=signal.publisher, published_at=signal.published_at)


class ClusterOut(CamelModel):
    """묶거나 뺀 뒤 기사의 묶음"""

    signal_id: UUID
    duplicates: list[DuplicateOut]

    @classmethod
    def of(cls, signal_id: UUID, members: list[Signal]) -> Self:
        """기사 id와 묶음의 다른 기사들로 조립"""
        return cls(signal_id=signal_id, duplicates=[DuplicateOut.of(member) for member in members if member.id != signal_id])


class ClusterRequest(CamelModel):
    """묶음을 합칠 상대 기사"""

    target_signal_id: UUID


class ArticleDepartmentOut(CamelModel):
    """기사 문장에서 읽은 담당 부서와 근거"""

    name: str
    evidence: str | None

    @classmethod
    def of(cls, signal: Signal) -> Self | None:
        """기사의 분석으로 조립, 부서가 없으면 None"""
        analysis = signal.analysis

        if analysis is None or not analysis.dept_name:
            return None

        return cls(name=analysis.dept_name, evidence=analysis.dept_evidence)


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

    @classmethod
    def of(
        cls, signal: Signal, judgment: TierJudgment, mark: SignalMark | None, members: list[Signal], today: date
    ) -> Self:
        """기사와 판정, 내 표시, 묶음 기사들, 오늘 날짜로 조립"""
        open_date = signal.analysis.expected_open_date if signal.analysis else None
        return cls(
            id=signal.id,
            title=signal.title,
            publisher=signal.publisher,
            published_at=signal.published_at,
            org_name=signal.analysis.org_name if signal.analysis else None,
            facility_type=signal.analysis.facility_type if signal.analysis else None,
            topic_type=signal.analysis.topic_type if signal.analysis else None,
            tier=judgment.tier,
            tier_reason=judgment.reason,
            lowered_reason=judgment.lowered_reason,
            expected_open_date=open_date,
            expected_open_text=signal.analysis.expected_open_text if signal.analysis else None,
            budget_stage=signal.analysis.budget_stage if signal.analysis else None,
            budget_amount_krw=signal.analysis.budget_amount_krw if signal.analysis else None,
            days_until_open=(open_date - today).days if open_date else None,
            organization_id=signal.analysis.organization_id if signal.analysis else None,
            article_department=ArticleDepartmentOut.of(signal),
            my_marks=MarksOut.of(mark),
            article_url=signal.article_url,
            duplicates=[
                DuplicateOut.of(member)
                for member in members
                if member.cluster_id == signal.cluster_id and member.id != signal.id
            ],
            overridden=signal.override is not None,
        )


class FeedData(ListData[SignalCardOut]):
    """피드 목록 탭별 건수와 카드"""

    counts: TierCountsOut

    @classmethod
    def of(cls, counts: TierCountsOut, items: list[SignalCardOut], page: int, size: int, total_items: int) -> Self:
        """탭별 건수와 카드, 페이지 정보로 조립"""
        return cls(counts=counts, items=items, page=PageOut(page=page, size=size, total_items=total_items))


class RestoreOut(CamelModel):
    """되돌린 뒤 다시 판정한 단계"""

    signal_id: UUID
    tier: Tier
    tier_reason: str
    lowered_reason: Annotated[LoweredReason, CamelValue] | None

    @classmethod
    def of(cls, signal_id: UUID, judgment: TierJudgment) -> Self:
        """기사 id와 다시 판정한 결과로 조립"""
        return cls(
            signal_id=signal_id, tier=judgment.tier, tier_reason=judgment.reason, lowered_reason=judgment.lowered_reason
        )


class DepartmentRequest(CamelModel):
    """담당자가 확인한 부서 이름과 대표 번호"""

    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
    phone: Annotated[str, StringConstraints(pattern=r"^[0-9-]{1,20}$")] | None = None


class DepartmentUpdateOut(CamelModel):
    """고쳐 적은 뒤 카드에 보일 부서"""

    signal_id: UUID
    name: str
    phone: str | None

    @classmethod
    def of(cls, signal_id: UUID, name: str, phone: str | None) -> Self:
        """기사 id와 고쳐 적은 부서로 조립"""
        return cls(signal_id=signal_id, name=name, phone=phone)


class SignalDetailOut(SignalCardOut):
    """펼친 카드, 근거와 참고 사례 포함"""

    evidence_sentence: str | None
    keywords: list[str]

    @classmethod
    def of(
        cls, signal: Signal, judgment: TierJudgment, mark: SignalMark | None, members: list[Signal], today: date
    ) -> Self:
        """카드 한 장에 근거 문장과 키워드를 더해 조립"""
        return cls(
            **dict(SignalCardOut.of(signal, judgment, mark, members, today)),
            evidence_sentence=signal.analysis.evidence_sentence if signal.analysis else None,
            keywords=(signal.analysis.keywords if signal.analysis else None) or [],
        )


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

    @classmethod
    def of(cls, signal_id: UUID, status: AnalysisStatus) -> Self:
        """기사 id와 분석 상태로 조립"""
        return cls(signal_id=signal_id, status=status)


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

    @classmethod
    def of(cls, signal_id: UUID, status: AnalysisStatus, signal: SignalDetailOut | None) -> Self:
        """기사 id와 상태, 끝난 카드로 조립"""
        return cls(
            signal_id=signal_id,
            status=status,
            signal=signal,
            error=AnalysisErrorOut() if status == AnalysisStatus.FAILED else None,
        )


class CollectRequest(CamelModel):
    """수집한 기사 주소 하나"""

    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000, pattern=r"^https?://\S+$")]


class NewUrlsData(CamelModel):
    """아직 저장하지 않은 기사 주소 묶음"""

    urls: Annotated[list[str], Field(max_length=600)]

    @classmethod
    def of(cls, urls: list[str]) -> Self:
        """기사 주소 목록으로 조립"""
        return cls(urls=urls)


class CollectedOut(CamelModel):
    """접수한 수집 기사, 접수하지 않았으면 signalId 가 null"""

    signal_id: UUID | None
    title: str | None = None
    body: str | None = None
    published_at: date | None = None
    published_at_known: bool = False

    @classmethod
    def of(cls, signal_id: UUID, title: str, body: str, published_at: date, published_at_known: bool) -> Self:
        """접수한 기사의 id와 제목 본문 발행일로 조립"""
        return cls(
            signal_id=signal_id, title=title, body=body, published_at=published_at, published_at_known=published_at_known
        )

    @classmethod
    def skipped(cls) -> Self:
        """접수하지 않은 기사의 빈 응답"""
        return cls(signal_id=None)


class CollectedAnalysisRequest(CamelModel):
    """적재 람다가 낸 모델 출력과 청크 임베딩"""

    raw: dict[str, Any]
    vectors: Annotated[list[Annotated[list[float], Field(min_length=1024, max_length=1024)]], Field(max_length=5)]
    published_at_known: bool
    latency_ms: Annotated[int, Field(ge=0)]


class CollectedFailureRequest(CamelModel):
    """적재 람다가 알리는 분석 실패 사유"""

    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
