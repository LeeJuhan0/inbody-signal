from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app import deps
from app.comments import service
from app.comments.schemas import CommentOut, CommentRequest
from app.core.schemas import ApiResponse, ListData

router = APIRouter(prefix="/api", tags=["comments"])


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
