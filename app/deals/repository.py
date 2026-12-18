from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.deals.enums import DealStage, OrgPurchased, PurchaseRoute
from app.deals.exceptions import DealNotFoundError
from app.deals.models import Deal, DealResult, DealStageHistory
from app.feed.enums import LoweredReason, Tier


async def save_deal(
    session: AsyncSession,
    signal_id: UUID,
    owner_id: UUID,
    claimed_at: datetime,
    claimed_tier: Tier,
    claimed_lowered_reason: LoweredReason | None,
) -> Deal:
    """첫 단계의 영업 건과 단계 진입 기록 저장"""
    deal = Deal(
        signal_id=signal_id,
        owner_id=owner_id,
        stage=DealStage.ASSIGNED,
        stage_changed_at=claimed_at,
        claimed_tier=claimed_tier,
        claimed_lowered_reason=claimed_lowered_reason,
    )
    session.add(deal)
    await session.flush()
    session.add(DealStageHistory(deal_id=deal.id, stage=deal.stage, entered_at=claimed_at, changed_by_id=owner_id))
    return deal


def save_stage_history(session: AsyncSession, deal: Deal, changed_by_id: UUID) -> None:
    """바뀐 단계의 진입 기록 저장"""
    session.add(
        DealStageHistory(deal_id=deal.id, stage=deal.stage, entered_at=deal.stage_changed_at, changed_by_id=changed_by_id)
    )


async def get_deal_for_update(session: AsyncSession, deal_id: UUID) -> Deal:
    """영업 건 잠금 조회, 없으면 예외"""
    deal = (await session.scalars(select(Deal).where(Deal.id == deal_id).with_for_update())).one_or_none()

    if deal is None:
        raise DealNotFoundError()

    return deal


async def save_result(
    session: AsyncSession,
    deal_id: UUID,
    inbody_won: bool,
    org_purchased: OrgPurchased,
    purchase_route: PurchaseRoute,
    bid_notice_no: str | None,
    contract_amount_krw: int | None,
    note: str | None,
    recorded_at: datetime,
) -> DealResult:
    """영업 건의 결과를 새로 넣거나 덮어쓰기"""
    result = await session.get(DealResult, deal_id) or DealResult(deal_id=deal_id)
    result.record(inbody_won, org_purchased, purchase_route, bid_notice_no, contract_amount_krw, note, recorded_at)
    session.add(result)
    await session.flush()
    return result


def _with_filters[T: tuple](
    statement: Select[T], owner_id: UUID | None, stage: DealStage | None, is_closed: bool | None
) -> Select[T]:
    """담당자, 단계, 종결 여부 조건 붙이기"""
    if owner_id is not None:
        statement = statement.where(Deal.owner_id == owner_id)

    if stage is not None:
        statement = statement.where(Deal.stage == stage)

    if is_closed is True:
        statement = statement.where(Deal.stage == DealStage.CLOSED)

    if is_closed is False:
        statement = statement.where(Deal.stage != DealStage.CLOSED)
    return statement


async def list_deals(
    session: AsyncSession,
    owner_id: UUID | None,
    stage: DealStage | None,
    is_closed: bool | None,
    offset: int,
    limit: int,
) -> list[Deal]:
    """조건에 맞는 영업 건과 결과를 최근 수정순으로 한 페이지"""
    statement = _with_filters(select(Deal).options(joinedload(Deal.result)), owner_id, stage, is_closed)
    statement = statement.order_by(Deal.updated_at.desc(), Deal.id.desc()).offset(offset).limit(limit)
    return list(await session.scalars(statement))


async def count_deals(session: AsyncSession, owner_id: UUID | None, stage: DealStage | None, is_closed: bool | None) -> int:
    """조건에 맞는 영업 건 수"""
    statement = _with_filters(select(func.count()).select_from(Deal), owner_id, stage, is_closed)
    return await session.scalar(statement) or 0


async def get_deal(session: AsyncSession, deal_id: UUID) -> Deal:
    """영업 건 한 건과 결과, 없으면 예외"""
    statement = select(Deal).where(Deal.id == deal_id).options(joinedload(Deal.result))
    deal = (await session.scalars(statement)).one_or_none()

    if deal is None:
        raise DealNotFoundError()

    return deal


async def count_won_deals(session: AsyncSession, owner_id: UUID) -> int:
    """담당자가 인바디 수주로 끝낸 영업 건 수"""
    statement = (
        select(func.count())
        .select_from(Deal)
        .join(DealResult, DealResult.deal_id == Deal.id)
        .where(Deal.owner_id == owner_id, DealResult.inbody_won.is_(True))
    )
    return await session.scalar(statement) or 0


async def list_deals_of_signals(session: AsyncSession, signal_ids: list[UUID]) -> list[Deal]:
    """기사들에 잡힌 영업 건"""
    return list(await session.scalars(select(Deal).where(Deal.signal_id.in_(signal_ids))))


async def find_deal_of_signal(session: AsyncSession, signal_id: UUID) -> Deal | None:
    """기사에 잡힌 영업 건, 없으면 None"""
    return (await session.scalars(select(Deal).where(Deal.signal_id == signal_id))).one_or_none()
