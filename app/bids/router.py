from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app import deps
from app.bids import service
from app.bids.schemas import NoticeOut, ProcurementOut
from app.core.schemas import ApiResponse, ItemsData

router = APIRouter(prefix="/api", tags=["bids"], dependencies=[Depends(deps.get_current_user_id)])


@router.get("/bids/procurements", response_model=ApiResponse[ItemsData[ProcurementOut]])
async def list_procurements(
    signal_ids: deps.SignalIds, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[ItemsData[ProcurementOut]]:
    """기사별 조달 대조 요약 묶음 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.list_procurements(session, signal_ids))


@router.get("/bids/notices", response_model=ApiResponse[ItemsData[NoticeOut]])
async def list_notices(
    session: deps.DbSession,
    notice_nos: Annotated[list[str], Query(alias="noticeNos", min_length=1, max_length=50)],
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ItemsData[NoticeOut]]:
    """공고 번호 묶음으로 공고 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.list_notices(session, notice_nos))
