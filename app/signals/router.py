from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app import deps
from app.core.schemas import ApiResponse
from app.signals import service
from app.signals.enums import Tier
from app.signals.schemas import FeedData

router = APIRouter(prefix="/api/signals", tags=["signals"])


@router.get("", response_model=ApiResponse[FeedData])
def list_feed(
    session: deps.DbSession,
    tier: Tier = Tier.NOW,
    facility_type: str | None = Query(default=None, alias="facilityType", min_length=1, max_length=30),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[FeedData]:
    """탭별 건수와 기사 카드 목록"""
    return ApiResponse(trace_id=trace_id, data=service.list_feed(session, user_id, tier, facility_type, page, size))
