from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app import deps
from app.admin import service
from app.admin.schemas import (
    EvaluationOut,
    IngestOut,
    ImpactOut,
    InquiryDetailOut,
    InquiryListItemOut,
    InquiryUpdateRequest,
    OverviewOut,
    RepDealsOut,
    RepsOut,
    RuleErrorsOut,
)
from app.core.schemas import ApiResponse, ListData
from app.inquiries.enums import InquiryStatus, InquiryType

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(deps.get_admin_user_id)])

_STATUSES = {"open": InquiryStatus.OPEN, "answered": InquiryStatus.ANSWERED, "all": None}


@router.get("/inquiries", response_model=ApiResponse[ListData[InquiryListItemOut]])
async def list_inquiries(
    session: deps.DbSession,
    inquiry_status: Literal["open", "answered", "all"] = Query(default="open", alias="status"),
    inquiry_type: InquiryType | None = Query(default=None, alias="type"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ListData[InquiryListItemOut]]:
    """관리자 문의함 목록"""
    data = await service.list_inquiries(session, _STATUSES[inquiry_status], inquiry_type, page, size)
    return ApiResponse(trace_id=trace_id, data=data)


@router.get("/inquiries/{inquiry_id}", response_model=ApiResponse[InquiryDetailOut])
async def get_inquiry(
    inquiry_id: UUID, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[InquiryDetailOut]:
    """관리자 문의 한 건 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_inquiry(session, inquiry_id))


@router.patch("/inquiries/{inquiry_id}", response_model=ApiResponse[InquiryDetailOut])
async def update_inquiry(
    inquiry_id: UUID,
    request_body: InquiryUpdateRequest,
    session: deps.DbSession,
    admin_id: UUID = Depends(deps.get_admin_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[InquiryDetailOut]:
    """문의 처리 상태와 내부 메모 수정"""
    return ApiResponse(trace_id=trace_id, data=await service.update_inquiry(session, admin_id, inquiry_id, request_body))


@router.get("/overview", response_model=ApiResponse[OverviewOut])
async def get_overview(
    session: deps.DbSession,
    first_day: date | None = Query(default=None, alias="from"),
    last_day: date | None = Query(default=None, alias="to"),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[OverviewOut]:
    """대시보드 머리 숫자"""
    return ApiResponse(trace_id=trace_id, data=await service.get_overview(session, first_day, last_day))


@router.get("/reps", response_model=ApiResponse[RepsOut])
async def list_reps(
    session: deps.DbSession,
    first_day: date | None = Query(default=None, alias="from"),
    last_day: date | None = Query(default=None, alias="to"),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[RepsOut]:
    """담당자별 처리 현황 표"""
    return ApiResponse(trace_id=trace_id, data=await service.list_reps(session, first_day, last_day))


@router.get("/reps/{user_id}/deals", response_model=ApiResponse[RepDealsOut])
async def list_rep_deals(
    user_id: UUID,
    session: deps.DbSession,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[RepDealsOut]:
    """한 담당자의 건별 타임라인"""
    return ApiResponse(trace_id=trace_id, data=await service.list_rep_deals(session, user_id, page, size))


@router.get("/impact", response_model=ApiResponse[ImpactOut])
async def get_impact(
    session: deps.DbSession,
    first_day: date | None = Query(default=None, alias="from"),
    last_day: date | None = Query(default=None, alias="to"),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ImpactOut]:
    """효과 지표 세 묶음"""
    return ApiResponse(trace_id=trace_id, data=await service.get_impact(session, first_day, last_day))


@router.get("/evaluation", response_model=ApiResponse[EvaluationOut])
async def get_evaluation(
    session: deps.DbSession,
    first_day: date | None = Query(default=None, alias="from"),
    last_day: date | None = Query(default=None, alias="to"),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[EvaluationOut]:
    """판정 품질 지표"""
    return ApiResponse(trace_id=trace_id, data=await service.get_evaluation(session, first_day, last_day))


@router.get("/ingest", response_model=ApiResponse[IngestOut])
async def get_ingest(session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)) -> ApiResponse[IngestOut]:
    """기사 적재 현황"""
    return ApiResponse(trace_id=trace_id, data=await service.get_ingest(session))


@router.get("/evaluation/errors", response_model=ApiResponse[RuleErrorsOut])
async def list_rule_errors(
    session: deps.DbSession,
    first_day: date | None = Query(default=None, alias="from"),
    last_day: date | None = Query(default=None, alias="to"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[RuleErrorsOut]:
    """규칙이 틀린 기사 목록"""
    return ApiResponse(trace_id=trace_id, data=await service.list_rule_errors(session, first_day, last_day, page, size))
