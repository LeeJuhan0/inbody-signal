from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, StringConstraints, field_validator, model_validator

from app.auth.models import User
from app.core.schemas import CamelModel, CamelValue, PageOut, SnakeInput, UserRefOut
from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.deals.models import Deal, DealResult
from app.feed.enums import EvalLabel, Tier
from app.feed.models import Signal, SignalAnalysis


class SignalOwnerOut(CamelModel):
    """기사 한 건의 담당자"""

    signal_id: UUID
    owner: UserRefOut

    @classmethod
    def of(cls, deal: Deal, owner_name: str) -> Self:
        """영업 건과 담당자 이름으로 조립"""
        return cls(signal_id=deal.signal_id, owner=UserRefOut.of(deal.owner_id, owner_name))


class ClaimOut(CamelModel):
    """담당 지정으로 만든 영업 건과 바뀐 단계"""

    deal_id: UUID
    signal_id: UUID
    owner: UserRefOut
    stage: Annotated[DealStage, CamelValue]
    tier: Tier
    tier_reason: str

    @classmethod
    def of(cls, deal: Deal, signal: Signal, owner: User, tier: Tier, tier_reason: str) -> Self:
        """영업 건, 기사, 담당자, 판정 단계로 조립"""
        return cls(
            deal_id=deal.id,
            signal_id=signal.id,
            owner=UserRefOut.of(owner.id, owner.name),
            stage=deal.stage,
            tier=tier,
            tier_reason=tier_reason,
        )


class DealSignalOut(CamelModel):
    """영업 건의 원 기사"""

    signal_id: UUID
    title: str
    org_name: str | None
    article_url: str

    @classmethod
    def of(cls, signal: Signal, analysis: SignalAnalysis | None) -> Self:
        """기사와 분석으로 조립"""
        return cls(
            signal_id=signal.id,
            title=signal.title,
            org_name=analysis.org_name if analysis else None,
            article_url=signal.article_url,
        )


class MeetingOut(CamelModel):
    """미팅이 잡혔는지와 일시"""

    scheduled: bool
    at: datetime | None

    @classmethod
    def of(cls, deal: Deal) -> Self:
        """영업 건의 미팅 일시로 조립"""
        return cls(scheduled=deal.meeting_at is not None, at=deal.meeting_at)


class ContactOut(CamelModel):
    """상대 담당자 연락처, 권한 있는 사람만"""

    name: str | None
    email: str | None
    phone: str | None

    @classmethod
    def of(cls, deal: Deal) -> Self:
        """영업 건의 연락처로 조립"""
        return cls(name=deal.contact_name, email=deal.contact_email, phone=deal.contact_phone)


class DealResultOut(CamelModel):
    """영업 건의 종결 결과"""

    inbody_won: bool
    org_purchased: OrgPurchased
    purchase_route: Annotated[PurchaseRoute, CamelValue]
    bid_notice_no: str | None
    contract_amount_krw: int | None
    note: str | None
    recorded_at: datetime

    @classmethod
    def of(cls, result: DealResult, is_private_visible: bool) -> Self:
        """종결 결과로 조립, 계약 금액은 권한 있는 사람만"""
        return cls(
            inbody_won=result.inbody_won,
            org_purchased=result.org_purchased,
            purchase_route=result.purchase_route,
            bid_notice_no=result.bid_notice_no,
            contract_amount_krw=result.contract_amount_krw if is_private_visible else None,
            note=result.note,
            recorded_at=result.updated_at,
        )


class DealOut(CamelModel):
    """영업 건 한 건"""

    deal_id: UUID
    signal: DealSignalOut
    owner: UserRefOut
    target_product: str | None
    stage: Annotated[DealStage, CamelValue]
    meeting: MeetingOut
    contact: ContactOut | None
    contact_visible: bool
    result: DealResultOut | None
    version: int
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(
        cls, deal: Deal, signal: Signal, analysis: SignalAnalysis | None, owner_name: str, is_private_visible: bool
    ) -> Self:
        """보는 사람의 권한에 맞춘 영업 건 조립"""
        has_contact = bool(deal.contact_name or deal.contact_email or deal.contact_phone)
        return cls(
            deal_id=deal.id,
            signal=DealSignalOut.of(signal, analysis),
            owner=UserRefOut.of(deal.owner_id, owner_name),
            target_product=deal.target_product,
            stage=deal.stage,
            meeting=MeetingOut.of(deal),
            contact=ContactOut.of(deal) if is_private_visible and has_contact else None,
            contact_visible=is_private_visible,
            result=DealResultOut.of(deal.result, is_private_visible) if deal.result is not None else None,
            version=deal.version,
            created_at=deal.created_at,
            updated_at=deal.updated_at,
        )


class MeetingRequest(CamelModel):
    """미팅이 잡혔는지와 일시 요청"""

    scheduled: bool
    at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _check_at(self) -> Self:
        """잡힌 미팅에만 일시가 있는지 확인"""
        if self.scheduled != (self.at is not None):
            raise ValueError("scheduled 와 at 이 맞지 않습니다")

        return self


class ContactRequest(CamelModel):
    """상대 담당자 연락처 요청"""

    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=50)] | None = None
    email: Annotated[str, StringConstraints(max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")] | None = None
    phone: Annotated[str, StringConstraints(max_length=20, pattern=r"^[0-9-]+$")] | None = None

    @model_validator(mode="after")
    def _check_reachable(self) -> Self:
        """이메일과 전화 중 하나 이상 확인"""
        if self.email is None and self.phone is None:
            raise ValueError("email 과 phone 중 하나는 있어야 합니다")

        return self


class DealUpdateRequest(CamelModel):
    """영업 건 수정 요청, 보낸 키만 반영"""

    version: Annotated[int, Field(ge=1)]
    target_product: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    stage: Annotated[DealStage | None, SnakeInput] = None
    meeting: MeetingRequest | None = None
    contact: ContactRequest | None = None

    @field_validator("stage")
    @classmethod
    def _reject_closed(cls, stage: DealStage | None) -> DealStage | None:
        """종결은 결과 기록으로만 가능"""
        if stage == DealStage.CLOSED:
            raise ValueError("closed 로는 바꿀 수 없습니다")

        return stage


class ResultRequest(CamelModel):
    """영업 결과 기록 요청"""

    version: Annotated[int, Field(ge=1)]
    inbody_won: bool
    org_purchased: OrgPurchased
    purchase_route: Annotated[PurchaseRoute, SnakeInput]
    bid_notice_no: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] | None = None
    contract_amount_krw: Annotated[int, Field(ge=0)] | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)] | None = None

    @model_validator(mode="after")
    def _check_combination(self) -> Self:
        """수주, 구매 여부, 구매 경로, 금액의 조합 확인"""
        has_route = self.purchase_route != PurchaseRoute.NONE

        if self.inbody_won and self.org_purchased != OrgPurchased.YES:
            raise ValueError("수주했으면 기관이 구매한 것이어야 합니다")

        if self.org_purchased == OrgPurchased.NO and has_route:
            raise ValueError("구매하지 않았으면 구매 경로가 없어야 합니다")

        if self.org_purchased == OrgPurchased.YES and not has_route:
            raise ValueError("구매했으면 구매 경로가 있어야 합니다")

        if not self.inbody_won and self.contract_amount_krw is not None:
            raise ValueError("계약 금액은 수주했을 때만 받습니다")

        return self


class ResultRecordedOut(CamelModel):
    """기록된 결과와 평가 데이터 환류 여부"""

    deal_id: UUID
    stage: Annotated[DealStage, CamelValue]
    result: DealResultOut
    eval_row_created: bool
    label: EvalLabel | None
    version: int

    @classmethod
    def of(
        cls, deal: Deal, result: DealResult, is_private_visible: bool, is_created: bool, label: EvalLabel | None
    ) -> Self:
        """영업 건, 기록된 결과, 환류 여부로 조립"""
        return cls(
            deal_id=deal.id,
            stage=deal.stage,
            result=DealResultOut.of(result, is_private_visible),
            eval_row_created=is_created,
            label=label,
            version=deal.version,
        )


class ProfileStatsOut(CamelModel):
    """담당자의 영업 건 수 요약"""

    total: int
    in_progress: int
    won: int

    @classmethod
    def of(cls, total: int, in_progress: int, won: int) -> Self:
        """전체, 진행 중, 수주 건수로 조립"""
        return cls(total=total, in_progress=in_progress, won=won)


class ProfileDealOut(CamelModel):
    """프로필에 보이는 담당 기사 한 건"""

    signal_id: UUID
    deal_id: UUID
    title: str
    org_name: str | None
    facility_type: str | None
    stage: Annotated[DealStage, CamelValue]

    @classmethod
    def of(cls, deal: Deal, signal: Signal, analysis: SignalAnalysis | None) -> Self:
        """영업 건, 기사, 분석으로 조립"""
        return cls(
            signal_id=signal.id,
            deal_id=deal.id,
            title=signal.title,
            org_name=analysis.org_name if analysis else None,
            facility_type=analysis.facility_type if analysis else None,
            stage=deal.stage,
        )


class ProfileData(CamelModel):
    """담당자 프로필과 담당 기사 한 페이지"""

    user: UserRefOut
    stats: ProfileStatsOut
    items: list[ProfileDealOut]
    page: PageOut

    @classmethod
    def of(cls, user: User, stats: ProfileStatsOut, items: list[ProfileDealOut], page: int, size: int) -> Self:
        """담당자, 건수 요약, 담당 기사 한 페이지로 조립"""
        return cls(
            user=UserRefOut.of(user.id, user.name),
            stats=stats,
            items=items,
            page=PageOut(page=page, size=size, total_items=stats.total),
        )
