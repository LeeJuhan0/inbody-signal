from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, status

from app import deps
from app.core.schemas import ApiResponse
from app.feed import service
from app.feed.enums import AnalysisStatus, Tier
from app.feed.schemas import (
    CollectedAnalysisRequest,
    CollectedFailureRequest,
    CollectedOut,
    CollectRequest,
    NewUrlsData,
    AnalysisOut,
    SignalSubmitOut,
    SignalSubmitRequest,
    SignalDetailOut,
    ClusterOut,
    ClusterRequest,
    DepartmentRequest,
    DepartmentUpdateOut,
    FeedData,
    RestoreOut,
)

router = APIRouter(prefix="/api", tags=["feed"])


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


internal_router = APIRouter(
    prefix="/api/internal", tags=["internal"], dependencies=[Depends(deps.verify_internal_token)]
)


@internal_router.post("/articles/new-urls", response_model=ApiResponse[NewUrlsData])
async def list_new_urls(
    request: NewUrlsData, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[NewUrlsData]:
    """수집 람다가 찾은 주소 가운데 새 주소만"""
    return ApiResponse(trace_id=trace_id, data=NewUrlsData(urls=await service.list_new_urls(session, request.urls)))


@internal_router.post("/articles", response_model=ApiResponse[CollectedOut])
async def accept_collected(
    request: CollectRequest, session: deps.DbSession, trace_id: str = Depends(deps.get_trace_id)
) -> ApiResponse[CollectedOut]:
    """적재 람다가 큐에서 받은 기사 접수"""
    return ApiResponse(trace_id=trace_id, data=await service.accept_collected(session, request.url))


@internal_router.put("/articles/{signal_id}/analysis", status_code=status.HTTP_204_NO_CONTENT)
async def save_collected_analysis(signal_id: UUID, request: CollectedAnalysisRequest, session: deps.DbSession) -> None:
    """적재 람다가 낸 분석 저장"""
    await service.save_collected_analysis(session, signal_id, request)
    return None


@internal_router.put("/articles/{signal_id}/failure", status_code=status.HTTP_204_NO_CONTENT)
async def fail_collected(signal_id: UUID, request: CollectedFailureRequest, session: deps.DbSession) -> None:
    """적재 람다가 알린 분석 실패 기록"""
    await service.fail_collected(session, signal_id, request.reason)
    return None
