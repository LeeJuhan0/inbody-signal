from uuid import UUID

from fastapi import APIRouter, Depends

from app import deps
from app.cases import service
from app.cases.schemas import CaseOut
from app.core.schemas import ApiResponse

router = APIRouter(prefix="/api", tags=["cases"])


@router.get("/cases/{case_id}", response_model=ApiResponse[CaseOut], dependencies=[Depends(deps.get_current_user_id)])
async def get_case(
    case_id: UUID, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[CaseOut]:
    """참고 사례 한 건 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_case(session, case_id))
