from datetime import date, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.admin.enums import RuleErrorType
from app.core.schemas import CamelModel, CamelValue, PageOut, UserRefOut
from app.deals.enums import OrgPurchased, PurchaseRoute
from app.inquiries.enums import InquiryStatus, InquiryType
from app.signals.enums import EvalLabel, TopicType


class InquiryListItemOut(CamelModel):
    """문의함 목록의 한 줄, 내용 제외"""

    inquiry_id: UUID
    type: InquiryType
    title: str
    author_name: str
    created_at: datetime
    status: InquiryStatus
    version: int


class InquiryDetailOut(CamelModel):
    """문의 한 건의 내용과 처리 기록"""

    inquiry_id: UUID
    type: InquiryType
    title: str
    content: str
    author: UserRefOut
    created_at: datetime
    status: InquiryStatus
    admin_note: str | None
    answered_at: datetime | None
    answered_by: UserRefOut | None
    version: int


class InquiryUpdateRequest(CamelModel):
    """문의 처리 상태와 내부 메모 수정 요청"""

    version: Annotated[int, Field(ge=1)]
    status: InquiryStatus | None = None
    admin_note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @model_validator(mode="after")
    def _check_any_key(self) -> Self:
        """바꿀 키가 하나는 있는지 확인"""
        if self.status is None and "admin_note" not in self.model_fields_set:
            raise ValueError("바꿀 값이 없습니다")

        return self


class PeriodOut(CamelModel):
    """집계에 실제로 쓴 기간, 양 끝 포함"""

    from_: date = Field(serialization_alias="from")
    to: date


class OverviewTierCountsOut(CamelModel):
    """올라온 당시 판정으로 나눈 기사 수"""

    now: int
    watch: int
    lowered: int


class OverviewOut(CamelModel):
    """대시보드 맨 위의 숫자"""

    period: PeriodOut
    stats_updated_at: datetime | None
    collected_count: int
    tier_counts: OverviewTierCountsOut
    claimed_count: int
    closed_count: int
    open_inquiry_count: int
    won_count: int
    contract_amount_krw: int


class RepRowOut(CamelModel):
    """담당자 한 사람의 처리 현황 한 줄"""

    user_id: UUID
    name: str
    claimed_count: int
    open_count: int
    closed_count: int
    won_count: int
    median_days_to_claim: float | None
    median_days_to_close: float | None
    median_lead_days: float | None
    stale_count: int
    contract_amount_krw: int


class RepsOut(CamelModel):
    """담당자별 처리 현황 표"""

    period: PeriodOut
    stats_updated_at: datetime | None
    stale_days: int
    rows: list[RepRowOut]


class StageDatesOut(CamelModel):
    """단계마다 처음 들어간 날"""

    assigned: date | None = None
    contacted: date | None = None
    meeting: date | None = None
    quoted: date | None = None
    awaiting_order: date | None = None
    closed: date | None = None


class ResultSummaryOut(CamelModel):
    """결과 요약 세 값"""

    inbody_won: bool
    org_purchased: OrgPurchased
    purchase_route: Annotated[PurchaseRoute, CamelValue]


class RepDealOut(CamelModel):
    """담당자의 영업 건 한 줄과 단계별 진입일"""

    deal_id: UUID
    signal_title: str
    org_name: str | None
    published_at: date
    claimed_at: datetime
    stage_dates: StageDatesOut
    closed_at: datetime | None
    notice_date: date | None
    lead_days: int | None
    result: ResultSummaryOut | None
    contract_amount_krw: int | None


class RepDealsOut(CamelModel):
    """한 담당자의 건별 타임라인 한 페이지"""

    user: UserRefOut
    items: list[RepDealOut]
    page: PageOut


class RatioOut(CamelModel):
    """분자와 분모, 분모가 0이면 값 없음"""

    value: float | None
    count: int
    total: int


class LeadTimeOut(CamelModel):
    """공고보다 얼마나 먼저 움직였는지"""

    median_lead_days: float | None
    deals_before_notice: RatioOut


class AssumptionsOut(CamelModel):
    """절약 시간 추정에 쓴 가정값"""

    minutes_per_article: int


class ScreeningOut(CamelModel):
    """선별로 줄인 확인 시간의 추정"""

    lowered_count: int
    estimated_minutes_saved: int
    formula: str
    assumptions: AssumptionsOut


class FacilityRevenueOut(CamelModel):
    """시설 유형별 성사 건수와 금액"""

    facility_type: str | None
    won_count: int
    contract_amount_krw: int


class MonthRevenueOut(CamelModel):
    """결과를 기록한 달별 성사 건수와 금액"""

    month: str
    won_count: int
    contract_amount_krw: int


class RevenueOut(CamelModel):
    """서비스에 기록된 계약 금액"""

    won_count: int
    contract_amount_krw: int
    by_facility_type: list[FacilityRevenueOut]
    by_month: list[MonthRevenueOut]


class ImpactOut(CamelModel):
    """효과 지표 세 묶음"""

    period: PeriodOut
    stats_updated_at: datetime | None
    lead_time: LeadTimeOut
    screening: ScreeningOut
    revenue: RevenueOut


class MissedPreArticlesOut(CamelModel):
    """양성인데 내려간 기사"""

    count: int
    case_ids: list[UUID]


class ProcurementMatchOut(CamelModel):
    """조달 대조가 맞힌 비율 두 가지"""

    positive_found: RatioOut
    post_opening_already_ordered: RatioOut


class TopicLabelCountsOut(CamelModel):
    """주제 유형 하나의 라벨별 건수"""

    topic_type: TopicType
    positive: int
    negative: int
    irrelevant: int


class RuleFilterOut(CamelModel):
    """서비스 판정 규칙의 품질"""

    lowered_precision: RatioOut
    missed_pre_articles: MissedPreArticlesOut
    procurement_match: ProcurementMatchOut
    restore_count: int
    topic_type_by_label: list[TopicLabelCountsOut]


class SimilarityRunOut(CamelModel):
    """유사도 평가 실행 한 번"""

    evaluated_at: date
    embedding_model: str
    n_train: int
    n_test: int
    accuracy: float | None
    positive_precision: float | None
    positive_recall: float | None
    irrelevant_recall: float | None


class SimilarityOut(CamelModel):
    """참고 사례 유사도의 평가, 판정에는 쓰지 않음"""

    pre_article_auc: float | None
    runs: list[SimilarityRunOut]


class LabelCountsOut(CamelModel):
    """평가 데이터의 라벨별 건수"""

    positive: int
    negative: int
    irrelevant: int


class NegativeReasonCountsOut(CamelModel):
    """음성의 사유별 건수"""

    post_opening: int
    no_notice: int
    item_mismatch: int


class DatasetOut(CamelModel):
    """기간 안의 평가 데이터 현황"""

    total: int
    by_label: LabelCountsOut
    negative_by_reason: NegativeReasonCountsOut
    fed_back_rows: int


class ClusteringOut(CamelModel):
    """자동 묶기 횟수와 사람이 고친 횟수"""

    auto_count: int
    merge_count: int
    split_count: int


class EvaluationOut(CamelModel):
    """판정 품질 지표"""

    period: PeriodOut
    sample_size: int
    low_sample: bool
    rule_filter: RuleFilterOut
    similarity: SimilarityOut
    clustering: ClusteringOut
    dataset: DatasetOut


class RuleErrorOut(CamelModel):
    """규칙이 틀린 기사 한 줄"""

    error_type: Annotated[RuleErrorType, CamelValue]
    case_id: UUID
    title: str
    label: EvalLabel
    expected: str
    actual: str
    reason: str


class RuleErrorsOut(CamelModel):
    """규칙이 틀린 기사 한 페이지"""

    period: PeriodOut
    sample_size: int
    low_sample: bool
    items: list[RuleErrorOut]
    page: PageOut


class IngestFailureOut(CamelModel):
    """분석에 실패한 채 남은 기사 한 건"""

    signal_id: UUID
    title: str
    article_url: str
    reason: str | None
    attempt_count: int
    failed_at: datetime


class IngestRecentOut(CamelModel):
    """최근에 성공한 적재 한 건"""

    signal_id: UUID
    title: str
    latency_ms: int | None
    finished_at: datetime


class IngestOut(CamelModel):
    """기사 적재 현황"""

    window_hours: int
    succeeded_count: int
    per_half_hour: float
    avg_latency_ms: int | None
    failures: list[IngestFailureOut]
    recent: list[IngestRecentOut]
