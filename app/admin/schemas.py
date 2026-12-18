from collections import Counter
from datetime import date, datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.admin.enums import RuleErrorType
from app.admin.models import RuleError
from app.auth.models import User
from app.cases.models import SimEval
from app.core.schemas import CamelModel, CamelValue, PageOut, UserRefOut
from app.deals.enums import OrgPurchased, PurchaseRoute
from app.deals.models import Deal, DealResult
from app.inquiries.enums import InquiryStatus, InquiryType
from app.inquiries.models import Inquiry
from app.feed.enums import ClusterAction, EvalLabel, NegReason, TopicType
from app.feed.models import Signal, SignalAnalysis, SignalIngest


class InquiryListItemOut(CamelModel):
    """문의함 목록의 한 줄, 내용 제외"""

    inquiry_id: UUID
    type: InquiryType
    title: str
    author_name: str
    created_at: datetime
    status: InquiryStatus
    version: int

    @classmethod
    def of(cls, inquiry: Inquiry, author_name: str) -> Self:
        """문의와 문의자 이름으로 조립"""
        return cls(
            inquiry_id=inquiry.id,
            type=inquiry.type,
            title=inquiry.title,
            author_name=author_name,
            created_at=inquiry.created_at,
            status=inquiry.status,
            version=inquiry.version,
        )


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

    @classmethod
    def of(cls, inquiry: Inquiry, author: User, answerer: User | None) -> Self:
        """문의와 문의자, 처리한 관리자로 조립"""
        return cls(
            inquiry_id=inquiry.id,
            type=inquiry.type,
            title=inquiry.title,
            content=inquiry.content,
            author=UserRefOut.of(author.id, author.name),
            created_at=inquiry.created_at,
            status=inquiry.status,
            admin_note=inquiry.admin_note,
            answered_at=inquiry.answered_at,
            answered_by=UserRefOut.of(answerer.id, answerer.name) if answerer else None,
            version=inquiry.version,
        )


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

    @classmethod
    def of(cls, first: date, last: date) -> Self:
        """기간의 첫날과 끝날로 조립"""
        return cls(from_=first, to=last)


class OverviewTierCountsOut(CamelModel):
    """올라온 당시 판정으로 나눈 기사 수"""

    now: int
    watch: int
    lowered: int

    @classmethod
    def of(cls, now: int, watch: int, lowered: int) -> Self:
        """판정별 기사 수로 조립"""
        return cls(now=now, watch=watch, lowered=lowered)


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

    @classmethod
    def of(
        cls,
        first: date,
        last: date,
        stats_updated_at: datetime | None,
        signal_sums: tuple[int, int, int, int],
        user_sums: tuple[int, int, int, int],
        open_inquiry_count: int,
    ) -> Self:
        """기간과 기사 합, 담당자 합, 열린 문의 수로 조립"""
        collected, now, watch, lowered = signal_sums
        claimed, closed, won, amount = user_sums
        return cls(
            period=PeriodOut.of(first, last),
            stats_updated_at=stats_updated_at,
            collected_count=collected,
            tier_counts=OverviewTierCountsOut.of(now, watch, lowered),
            claimed_count=claimed,
            closed_count=closed,
            open_inquiry_count=open_inquiry_count,
            won_count=won,
            contract_amount_krw=amount,
        )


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

    @classmethod
    def of(
        cls,
        user_id: UUID,
        name: str,
        sums: tuple[int, int, int, int],
        open_count: int,
        median_days_to_claim: float | None,
        median_days_to_close: float | None,
        median_lead_days: float | None,
        stale_count: int,
    ) -> Self:
        """담당자와 기간 합, 열린 건수, 중앙값으로 조립"""
        claimed, closed, won, amount = sums
        return cls(
            user_id=user_id,
            name=name,
            claimed_count=claimed,
            open_count=open_count,
            closed_count=closed,
            won_count=won,
            median_days_to_claim=median_days_to_claim,
            median_days_to_close=median_days_to_close,
            median_lead_days=median_lead_days,
            stale_count=stale_count,
            contract_amount_krw=amount,
        )


class RepsOut(CamelModel):
    """담당자별 처리 현황 표"""

    period: PeriodOut
    stats_updated_at: datetime | None
    stale_days: int
    rows: list[RepRowOut]

    @classmethod
    def of(
        cls, first: date, last: date, stats_updated_at: datetime | None, stale_days: int, rows: list[RepRowOut]
    ) -> Self:
        """기간과 집계 시각, 방치 기준, 담당자 줄로 조립"""
        return cls(
            period=PeriodOut.of(first, last),
            stats_updated_at=stats_updated_at,
            stale_days=stale_days,
            rows=rows,
        )


class StageDatesOut(CamelModel):
    """단계마다 처음 들어간 날"""

    assigned: date | None = None
    contacted: date | None = None
    meeting: date | None = None
    quoted: date | None = None
    awaiting_order: date | None = None
    closed: date | None = None

    @classmethod
    def of(cls, stage_dates: dict[str, date]) -> Self:
        """단계 이름별 진입일로 조립"""
        return cls(**stage_dates)


class ResultSummaryOut(CamelModel):
    """결과 요약 세 값"""

    inbody_won: bool
    org_purchased: OrgPurchased
    purchase_route: Annotated[PurchaseRoute, CamelValue]

    @classmethod
    def of(cls, result: DealResult) -> Self:
        """영업 결과 한 건으로 조립"""
        return cls(
            inbody_won=result.inbody_won,
            org_purchased=result.org_purchased,
            purchase_route=result.purchase_route,
        )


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

    @classmethod
    def of(
        cls,
        deal: Deal,
        signal: Signal,
        analysis: SignalAnalysis | None,
        notice_date: date | None,
        result: DealResult | None,
        stage_dates: dict[str, date],
        lead_days: int | None,
    ) -> Self:
        """영업 건과 기사, 분석, 공고일, 결과, 단계별 진입일로 조립"""
        return cls(
            deal_id=deal.id,
            signal_title=signal.title,
            org_name=analysis.org_name if analysis else None,
            published_at=signal.published_at,
            claimed_at=deal.created_at,
            stage_dates=StageDatesOut.of(stage_dates),
            closed_at=result.created_at if result else None,
            notice_date=notice_date,
            lead_days=lead_days,
            result=ResultSummaryOut.of(result) if result else None,
            contract_amount_krw=result.contract_amount_krw if result and result.inbody_won else None,
        )


class RepDealsOut(CamelModel):
    """한 담당자의 건별 타임라인 한 페이지"""

    user: UserRefOut
    items: list[RepDealOut]
    page: PageOut

    @classmethod
    def of(cls, user: User, items: list[RepDealOut], page: int, size: int, total_items: int) -> Self:
        """담당자와 영업 건 줄, 페이지 정보로 조립"""
        return cls(
            user=UserRefOut.of(user.id, user.name),
            items=items,
            page=PageOut(page=page, size=size, total_items=total_items),
        )


class RatioOut(CamelModel):
    """분자와 분모, 분모가 0이면 값 없음"""

    value: float | None
    count: int
    total: int

    @classmethod
    def of(cls, value: float | None, count: int, total: int) -> Self:
        """비율과 분자, 분모로 조립"""
        return cls(value=value, count=count, total=total)


class LeadTimeOut(CamelModel):
    """공고보다 얼마나 먼저 움직였는지"""

    median_lead_days: float | None
    deals_before_notice: RatioOut

    @classmethod
    def of(cls, median_lead_days: float | None, deals_before_notice: RatioOut) -> Self:
        """앞선 날의 중앙값과 공고 전 비율로 조립"""
        return cls(median_lead_days=median_lead_days, deals_before_notice=deals_before_notice)


class AssumptionsOut(CamelModel):
    """절약 시간 추정에 쓴 가정값"""

    minutes_per_article: int

    @classmethod
    def of(cls, minutes_per_article: int) -> Self:
        """기사 한 건 확인 시간으로 조립"""
        return cls(minutes_per_article=minutes_per_article)


class ScreeningOut(CamelModel):
    """선별로 줄인 확인 시간의 추정"""

    lowered_count: int
    estimated_minutes_saved: int
    formula: str
    assumptions: AssumptionsOut

    @classmethod
    def of(cls, lowered_count: int, estimated_minutes_saved: int, formula: str, minutes_per_article: int) -> Self:
        """내려간 건수와 절약 시간 추정, 산식, 가정값으로 조립"""
        return cls(
            lowered_count=lowered_count,
            estimated_minutes_saved=estimated_minutes_saved,
            formula=formula,
            assumptions=AssumptionsOut.of(minutes_per_article),
        )


class FacilityRevenueOut(CamelModel):
    """시설 유형별 성사 건수와 금액"""

    facility_type: str | None
    won_count: int
    contract_amount_krw: int

    @classmethod
    def of(cls, facility_type: str | None, won_count: int, contract_amount_krw: int) -> Self:
        """시설 유형과 성사 건수, 금액으로 조립"""
        return cls(facility_type=facility_type, won_count=won_count, contract_amount_krw=contract_amount_krw)


class MonthRevenueOut(CamelModel):
    """결과를 기록한 달별 성사 건수와 금액"""

    month: str
    won_count: int
    contract_amount_krw: int

    @classmethod
    def of(cls, month: str, won_count: int, contract_amount_krw: int) -> Self:
        """달과 성사 건수, 금액으로 조립"""
        return cls(month=month, won_count=won_count, contract_amount_krw=contract_amount_krw)


class RevenueOut(CamelModel):
    """서비스에 기록된 계약 금액"""

    won_count: int
    contract_amount_krw: int
    by_facility_type: list[FacilityRevenueOut]
    by_month: list[MonthRevenueOut]

    @classmethod
    def of(
        cls,
        won_count: int,
        contract_amount_krw: int,
        by_facility_type: list[FacilityRevenueOut],
        by_month: list[MonthRevenueOut],
    ) -> Self:
        """성사 건수와 금액, 시설 유형별, 달별 줄로 조립"""
        return cls(
            won_count=won_count,
            contract_amount_krw=contract_amount_krw,
            by_facility_type=by_facility_type,
            by_month=by_month,
        )


class ImpactOut(CamelModel):
    """효과 지표 세 묶음"""

    period: PeriodOut
    stats_updated_at: datetime | None
    lead_time: LeadTimeOut
    screening: ScreeningOut
    revenue: RevenueOut

    @classmethod
    def of(
        cls,
        first: date,
        last: date,
        stats_updated_at: datetime | None,
        lead_time: LeadTimeOut,
        screening: ScreeningOut,
        revenue: RevenueOut,
    ) -> Self:
        """기간과 집계 시각, 효과 지표 세 묶음으로 조립"""
        return cls(
            period=PeriodOut.of(first, last),
            stats_updated_at=stats_updated_at,
            lead_time=lead_time,
            screening=screening,
            revenue=revenue,
        )


class MissedPreArticlesOut(CamelModel):
    """양성인데 내려간 기사"""

    count: int
    case_ids: list[UUID]

    @classmethod
    def of(cls, count: int, case_ids: list[UUID]) -> Self:
        """건수와 사례 id 목록으로 조립"""
        return cls(count=count, case_ids=case_ids)


class ProcurementMatchOut(CamelModel):
    """조달 대조가 맞힌 비율 두 가지"""

    positive_found: RatioOut
    post_opening_already_ordered: RatioOut

    @classmethod
    def of(cls, positive_found: RatioOut, post_opening_already_ordered: RatioOut) -> Self:
        """조달 대조 비율 두 가지로 조립"""
        return cls(positive_found=positive_found, post_opening_already_ordered=post_opening_already_ordered)


class TopicLabelCountsOut(CamelModel):
    """주제 유형 하나의 라벨별 건수"""

    topic_type: TopicType
    positive: int
    negative: int
    irrelevant: int

    @classmethod
    def of(cls, topic_type: TopicType, topic_labels: Counter[tuple[TopicType, EvalLabel]]) -> Self:
        """주제 유형과 주제별 라벨 건수로 조립"""
        return cls(
            topic_type=topic_type,
            positive=topic_labels[topic_type, EvalLabel.POSITIVE],
            negative=topic_labels[topic_type, EvalLabel.NEGATIVE],
            irrelevant=topic_labels[topic_type, EvalLabel.IRRELEVANT],
        )


class RuleFilterOut(CamelModel):
    """서비스 판정 규칙의 품질"""

    lowered_precision: RatioOut
    missed_pre_articles: MissedPreArticlesOut
    procurement_match: ProcurementMatchOut
    restore_count: int
    topic_type_by_label: list[TopicLabelCountsOut]

    @classmethod
    def of(
        cls,
        lowered_precision: RatioOut,
        missed_pre_articles: MissedPreArticlesOut,
        procurement_match: ProcurementMatchOut,
        restore_count: int,
        topic_type_by_label: list[TopicLabelCountsOut],
    ) -> Self:
        """규칙 품질 지표와 주제별 라벨 건수로 조립"""
        return cls(
            lowered_precision=lowered_precision,
            missed_pre_articles=missed_pre_articles,
            procurement_match=procurement_match,
            restore_count=restore_count,
            topic_type_by_label=topic_type_by_label,
        )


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

    @classmethod
    def of(cls, run: SimEval, evaluated_on: date) -> Self:
        """유사도 평가 기록과 실행 날짜로 조립"""
        return cls(
            evaluated_at=evaluated_on,
            embedding_model=run.embedding_model,
            n_train=run.n_train,
            n_test=run.n_test,
            accuracy=run.accuracy,
            positive_precision=run.positive_precision,
            positive_recall=run.positive_recall,
            irrelevant_recall=run.irrelevant_recall,
        )


class SimilarityOut(CamelModel):
    """참고 사례 유사도의 평가, 판정에는 쓰지 않음"""

    pre_article_auc: float | None
    runs: list[SimilarityRunOut]

    @classmethod
    def of(cls, pre_article_auc: float | None, runs: list[SimilarityRunOut]) -> Self:
        """AUC 값과 평가 실행 목록으로 조립"""
        return cls(pre_article_auc=pre_article_auc, runs=runs)


class LabelCountsOut(CamelModel):
    """평가 데이터의 라벨별 건수"""

    positive: int
    negative: int
    irrelevant: int

    @classmethod
    def of(cls, labels: Counter[EvalLabel]) -> Self:
        """라벨별 건수로 조립"""
        return cls(
            positive=labels[EvalLabel.POSITIVE],
            negative=labels[EvalLabel.NEGATIVE],
            irrelevant=labels[EvalLabel.IRRELEVANT],
        )


class NegativeReasonCountsOut(CamelModel):
    """음성의 사유별 건수"""

    post_opening: int
    no_notice: int
    item_mismatch: int

    @classmethod
    def of(cls, reasons: Counter[NegReason | None]) -> Self:
        """음성 사유별 건수로 조립"""
        return cls(
            post_opening=reasons[NegReason.POST_OPENING],
            no_notice=reasons[NegReason.NO_NOTICE],
            item_mismatch=reasons[NegReason.ITEM_MISMATCH],
        )


class DatasetOut(CamelModel):
    """기간 안의 평가 데이터 현황"""

    total: int
    by_label: LabelCountsOut
    negative_by_reason: NegativeReasonCountsOut
    fed_back_rows: int

    @classmethod
    def of(
        cls, total: int, labels: Counter[EvalLabel], reasons: Counter[NegReason | None], fed_back_rows: int
    ) -> Self:
        """전체 건수와 라벨별, 사유별, 환류 건수로 조립"""
        return cls(
            total=total,
            by_label=LabelCountsOut.of(labels),
            negative_by_reason=NegativeReasonCountsOut.of(reasons),
            fed_back_rows=fed_back_rows,
        )


class ClusteringOut(CamelModel):
    """자동 묶기 횟수와 사람이 고친 횟수"""

    auto_count: int
    merge_count: int
    split_count: int

    @classmethod
    def of(cls, cluster_edits: dict[ClusterAction, int]) -> Self:
        """경로별 묶기 횟수로 조립"""
        return cls(
            auto_count=cluster_edits.get(ClusterAction.AUTO, 0),
            merge_count=cluster_edits.get(ClusterAction.MERGE, 0),
            split_count=cluster_edits.get(ClusterAction.SPLIT, 0),
        )


class EvaluationOut(CamelModel):
    """판정 품질 지표"""

    period: PeriodOut
    sample_size: int
    low_sample: bool
    rule_filter: RuleFilterOut
    similarity: SimilarityOut
    clustering: ClusteringOut
    dataset: DatasetOut

    @classmethod
    def of(
        cls,
        first: date,
        last: date,
        sample_size: int,
        low_sample: bool,
        rule_filter: RuleFilterOut,
        similarity: SimilarityOut,
        clustering: ClusteringOut,
        dataset: DatasetOut,
    ) -> Self:
        """기간과 표본 크기, 품질 지표 네 묶음으로 조립"""
        return cls(
            period=PeriodOut.of(first, last),
            sample_size=sample_size,
            low_sample=low_sample,
            rule_filter=rule_filter,
            similarity=similarity,
            clustering=clustering,
            dataset=dataset,
        )


class RuleErrorOut(CamelModel):
    """규칙이 틀린 기사 한 줄"""

    error_type: Annotated[RuleErrorType, CamelValue]
    case_id: UUID
    title: str
    label: EvalLabel
    expected: str
    actual: str
    reason: str

    @classmethod
    def of(cls, error: RuleError) -> Self:
        """규칙 오류 한 건으로 조립"""
        return cls(
            error_type=error.error_type,
            case_id=error.fact.case_id,
            title=error.fact.title,
            label=error.fact.label,
            expected=error.expected,
            actual=error.actual,
            reason=error.reason,
        )


class RuleErrorsOut(CamelModel):
    """규칙이 틀린 기사 한 페이지"""

    period: PeriodOut
    sample_size: int
    low_sample: bool
    items: list[RuleErrorOut]
    page: PageOut

    @classmethod
    def of(
        cls,
        first: date,
        last: date,
        sample_size: int,
        low_sample: bool,
        items: list[RuleErrorOut],
        page: int,
        size: int,
        total_items: int,
    ) -> Self:
        """기간과 표본 크기, 오류 줄, 페이지 정보로 조립"""
        return cls(
            period=PeriodOut.of(first, last),
            sample_size=sample_size,
            low_sample=low_sample,
            items=items,
            page=PageOut(page=page, size=size, total_items=total_items),
        )


class IngestFailureOut(CamelModel):
    """분석에 실패한 채 남은 기사 한 건"""

    signal_id: UUID
    title: str
    article_url: str
    reason: str | None
    attempt_count: int
    failed_at: datetime

    @classmethod
    def of(cls, signal: Signal, ingest: SignalIngest | None) -> Self:
        """실패한 기사와 적재 기록으로 조립"""
        return cls(
            signal_id=signal.id,
            title=signal.title,
            article_url=signal.article_url,
            reason=ingest.error_reason if ingest else None,
            attempt_count=ingest.attempt_count if ingest else 0,
            failed_at=ingest.finished_at if ingest else signal.updated_at,
        )


class IngestRecentOut(CamelModel):
    """최근에 성공한 적재 한 건"""

    signal_id: UUID
    title: str
    latency_ms: int | None
    finished_at: datetime

    @classmethod
    def of(cls, signal: Signal, ingest: SignalIngest) -> Self:
        """기사와 성공한 적재 기록으로 조립"""
        return cls(
            signal_id=signal.id, title=signal.title, latency_ms=ingest.latency_ms, finished_at=ingest.finished_at
        )


class IngestOut(CamelModel):
    """기사 적재 현황"""

    window_hours: int
    succeeded_count: int
    per_half_hour: float
    avg_latency_ms: int | None
    failures: list[IngestFailureOut]
    recent: list[IngestRecentOut]

    @classmethod
    def of(
        cls,
        window_hours: int,
        succeeded_count: int,
        per_half_hour: float,
        avg_latency_ms: int | None,
        failures: list[IngestFailureOut],
        recent: list[IngestRecentOut],
    ) -> Self:
        """적재량과 걸린 시간, 실패와 최근 목록으로 조립"""
        return cls(
            window_hours=window_hours,
            succeeded_count=succeeded_count,
            per_half_hour=per_half_hour,
            avg_latency_ms=avg_latency_ms,
            failures=failures,
            recent=recent,
        )
