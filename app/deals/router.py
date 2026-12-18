from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app import deps
from app.core.schemas import ApiResponse, ItemsData, ListData, SnakeInput
from app.deals import service
from app.deals.enums import DealStage
from app.deals.schemas import (
    ClaimOut,
    DealOut,
    DealUpdateRequest,
    ProfileData,
    ResultRecordedOut,
    ResultRequest,
    SignalOwnerOut,
)

router = APIRouter(prefix="/api", tags=["deals"])

_IS_CLOSED = {"open": False, "closed": True, "all": None}


@router.post("/signals/{signal_id}/claim", response_model=ApiResponse[ClaimOut], status_code=status.HTTP_201_CREATED)
async def claim_signal(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ClaimOut]:
    """기사를 내 담당으로 지정"""
    return ApiResponse(trace_id=trace_id, data=await service.claim_signal(session, user_id, signal_id))


@router.get("/deals", response_model=ApiResponse[ListData[DealOut]])
async def list_deals(
    session: deps.DbSession,
    owner: Literal["me", "all"] = "all",
    stage: Annotated[DealStage | None, SnakeInput] = None,
    deal_status: Literal["open", "closed", "all"] = Query(default="open", alias="status"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ListData[DealOut]]:
    """영업 진행 목록"""
    data = await service.list_deals(session, user_id, owner == "me", stage, _IS_CLOSED[deal_status], page, size)
    return ApiResponse(trace_id=trace_id, data=data)


@router.get(
    "/deals/owners",
    response_model=ApiResponse[ItemsData[SignalOwnerOut]],
    dependencies=[Depends(deps.get_current_user_id)],
)
async def list_signal_owners(
    signal_ids: deps.SignalIds, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[ItemsData[SignalOwnerOut]]:
    """기사별 담당자 묶음 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.list_signal_owners(session, signal_ids))


@router.get("/deals/{deal_id}", response_model=ApiResponse[DealOut])
async def get_deal(
    deal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[DealOut]:
    """영업 건 한 건 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_deal(session, user_id, deal_id))


@router.patch("/deals/{deal_id}", response_model=ApiResponse[DealOut])
async def update_deal(
    deal_id: UUID,
    request_body: DealUpdateRequest,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[DealOut]:
    """담당자 본인의 영업 건 수정"""
    return ApiResponse(trace_id=trace_id, data=await service.update_deal(session, user_id, deal_id, request_body))


@router.post("/deals/{deal_id}/result", response_model=ApiResponse[ResultRecordedOut])
async def record_result(
    deal_id: UUID,
    request_body: ResultRequest,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ResultRecordedOut]:
    """담당자 본인의 영업 결과 기록"""
    return ApiResponse(trace_id=trace_id, data=await service.record_result(session, user_id, deal_id, request_body))


@router.get("/users/{user_id}", response_model=ApiResponse[ProfileData], dependencies=[Depends(deps.get_current_user_id)])
async def get_profile(
    user_id: UUID,
    session: deps.DbSession,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ProfileData]:
    """담당자 프로필과 담당 기사 목록"""
    return ApiResponse(trace_id=trace_id, data=await service.get_profile(session, user_id, page, size))
