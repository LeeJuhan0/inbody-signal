from uuid import UUID

from fastapi import APIRouter, Depends, status

from app import deps
from app.core.schemas import ApiResponse
from app.inquiries import service
from app.inquiries.schemas import InquiryCreatedOut, InquiryRequest

router = APIRouter(prefix="/api", tags=["inquiries"])


@router.post("/inquiries", response_model=ApiResponse[InquiryCreatedOut], status_code=status.HTTP_201_CREATED)
async def create_inquiry(
    request_body: InquiryRequest,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[InquiryCreatedOut]:
    """운영자에게 보내는 문의 접수"""
    return ApiResponse(trace_id=trace_id, data=await service.create_inquiry(session, user_id, request_body))
