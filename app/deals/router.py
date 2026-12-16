from uuid import UUID

from fastapi import APIRouter, Depends, status

from app import deps
from app.core.schemas import ApiResponse
from app.deals import service
from app.deals.schemas import ClaimOut

router = APIRouter(prefix="/api", tags=["deals"])


@router.post("/signals/{signal_id}/claim", response_model=ApiResponse[ClaimOut], status_code=status.HTTP_201_CREATED)
def claim_signal(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ClaimOut]:
    """기사를 내 담당으로 지정"""
    return ApiResponse(trace_id=trace_id, data=service.claim_signal(session, user_id, signal_id))
