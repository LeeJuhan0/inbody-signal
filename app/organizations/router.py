from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app import deps
from app.core.schemas import ApiResponse, ItemsData
from app.organizations import service
from app.organizations.schemas import DepartmentKey, DepartmentsOut

router = APIRouter(prefix="/api", tags=["organizations"], dependencies=[Depends(deps.get_current_user_id)])


@router.get("/organizations/departments", response_model=ApiResponse[ItemsData[DepartmentsOut]])
async def list_departments(
    session: deps.DbSession,
    keys: Annotated[list[DepartmentKey], Query(min_length=1, max_length=50)],
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ItemsData[DepartmentsOut]]:
    """기관과 시설 유형 묶음으로 담당 부서 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.list_departments(session, keys))
