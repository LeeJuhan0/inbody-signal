from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app import deps
from app.cases import service
from app.cases.schemas import CaseOut, PriceRangeOut, SignalChunksOut, SimilarOut
from app.core.schemas import ApiResponse, ItemsData

router = APIRouter(prefix="/api", tags=["cases"], dependencies=[Depends(deps.get_current_user_id)])


@router.get("/cases/chunks", response_model=ApiResponse[ItemsData[SignalChunksOut]])
async def list_signal_chunks(
    signal_ids: deps.SignalIds, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[ItemsData[SignalChunksOut]]:
    """기사별 청크 문장 묶음 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.list_signal_chunks(session, signal_ids))


@router.get("/cases/price-ranges", response_model=ApiResponse[ItemsData[PriceRangeOut]])
async def list_price_ranges(
    session: deps.DbSession,
    facility_types: Annotated[list[str], Query(alias="facilityTypes", min_length=1, max_length=50)],
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ItemsData[PriceRangeOut]]:
    """시설 유형별 과거 공고 금액 범위 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.list_price_ranges(session, facility_types))


@router.get("/cases/similar", response_model=ApiResponse[SimilarOut])
async def get_similar(
    session: deps.DbSession,
    signal_id: Annotated[UUID, Query(alias="signalId")],
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[SimilarOut]:
    """기사의 참고 사례와 유심히 볼 부분 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_similar(session, signal_id))


@router.get("/cases/{case_id}", response_model=ApiResponse[CaseOut])
async def get_case(
    case_id: UUID, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[CaseOut]:
    """참고 사례 한 건 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_case(session, case_id))
