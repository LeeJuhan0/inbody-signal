from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app import deps
from app.core.schemas import ApiResponse, ListData
from app.signals import service
from app.signals.enums import AnalysisStatus, Tier
from app.signals.schemas import (
    AnalysisOut,
    SignalSubmitOut,
    SignalSubmitRequest,
    CaseOut,
    SignalDetailOut,
    ClusterOut,
    ClusterRequest,
    CommentOut,
    CommentRequest,
    DepartmentRequest,
    DepartmentUpdateOut,
    FeedData,
    RestoreOut,
)

router = APIRouter(prefix="/api", tags=["signals"])


@router.get("/signals", response_model=ApiResponse[FeedData])
async def list_feed(
    session: deps.DbSession,
    tier: Tier = Tier.NOW,
    facility_type: str | None = Query(default=None, alias="facilityType", min_length=1, max_length=30),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[FeedData]:
    """탭별 건수와 기사 카드 목록"""
    return ApiResponse(trace_id=trace_id, data=await service.list_feed(session, user_id, tier, facility_type, page, size))


@router.post("/signals", response_model=ApiResponse[SignalSubmitOut], status_code=status.HTTP_202_ACCEPTED)
async def submit_signal(
    request: SignalSubmitRequest,
    background_tasks: BackgroundTasks,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[SignalSubmitOut]:
    """기사 주소 접수 뒤 분석 예약"""
    signal_id, published_at_known = await service.submit_signal(session, user_id, request)
    background_tasks.add_task(deps.analyze_signal, signal_id, published_at_known)
    return ApiResponse(trace_id=trace_id, data=SignalSubmitOut(signal_id=signal_id, status=AnalysisStatus.ANALYZING))


@router.get("/signals/{signal_id}/analysis", response_model=ApiResponse[AnalysisOut])
async def get_analysis(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[AnalysisOut]:
    """기사 넣기의 분석 진행 상태"""
    return ApiResponse(trace_id=trace_id, data=await service.get_analysis(session, user_id, signal_id))


@router.get("/signals/{signal_id}/comments", response_model=ApiResponse[ListData[CommentOut]])
async def list_comments(
    signal_id: UUID,
    session: deps.DbSession,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ListData[CommentOut]]:
    """기사의 댓글 목록"""
    return ApiResponse(trace_id=trace_id, data=await service.list_comments(session, user_id, signal_id, page, size))


@router.post(
    "/signals/{signal_id}/comments", response_model=ApiResponse[CommentOut], status_code=status.HTTP_201_CREATED
)
async def create_comment(
    signal_id: UUID,
    request_body: CommentRequest,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[CommentOut]:
    """로그인 사용자의 댓글 등록"""
    return ApiResponse(trace_id=trace_id, data=await service.create_comment(session, user_id, signal_id, request_body))


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: UUID, session: deps.DbSession, user_id: UUID = Depends(deps.get_current_user_id)
) -> None:
    """본인 댓글 삭제"""
    await service.delete_comment(session, user_id, comment_id)
    return None


@router.post("/signals/{signal_id}/restore", response_model=ApiResponse[RestoreOut])
async def restore_signal(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[RestoreOut]:
    """무관이나 담당자가 옮긴 기사 되돌리기"""
    return ApiResponse(trace_id=trace_id, data=await service.restore_signal(session, user_id, signal_id))


@router.post("/signals/{signal_id}/hold", response_model=ApiResponse[RestoreOut])
async def hold_signal(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[RestoreOut]:
    """기사를 담당자가 보류로 내리기"""
    return ApiResponse(trace_id=trace_id, data=await service.hold_signal(session, user_id, signal_id))


@router.post("/signals/{signal_id}/promote", response_model=ApiResponse[RestoreOut])
async def promote_signal(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[RestoreOut]:
    """기사를 담당자가 지금 연락으로 올리기"""
    return ApiResponse(trace_id=trace_id, data=await service.promote_signal(session, user_id, signal_id))


@router.post("/signals/{signal_id}/merge", response_model=ApiResponse[ClusterOut])
async def merge_cluster(
    signal_id: UUID,
    request_body: ClusterRequest,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ClusterOut]:
    """같은 사건의 기사끼리 묶기"""
    return ApiResponse(trace_id=trace_id, data=await service.merge_cluster(session, user_id, signal_id, request_body))


@router.post("/signals/{signal_id}/split", response_model=ApiResponse[ClusterOut])
async def split_cluster(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[ClusterOut]:
    """기사 한 건을 묶음에서 빼기"""
    return ApiResponse(trace_id=trace_id, data=await service.split_cluster(session, user_id, signal_id))


@router.put("/signals/{signal_id}/department", response_model=ApiResponse[DepartmentUpdateOut])
async def update_department(
    signal_id: UUID,
    request_body: DepartmentRequest,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[DepartmentUpdateOut]:
    """담당자가 확인한 부서 고쳐 적기"""
    return ApiResponse(trace_id=trace_id, data=await service.update_department(session, user_id, signal_id, request_body))


@router.get("/signals/{signal_id}", response_model=ApiResponse[SignalDetailOut])
async def get_signal_detail(
    signal_id: UUID,
    session: deps.DbSession,
    user_id: UUID = Depends(deps.get_current_user_id),
    trace_id: str = Depends(deps.get_trace_id),
) -> ApiResponse[SignalDetailOut]:
    """펼친 카드 한 장 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_signal_detail(session, user_id, signal_id))


@router.get("/cases/{case_id}", response_model=ApiResponse[CaseOut], dependencies=[Depends(deps.get_current_user_id)])
async def get_case(
    case_id: UUID, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[CaseOut]:
    """참고 사례 한 건 조회"""
    return ApiResponse(trace_id=trace_id, data=await service.get_case(session, case_id))
