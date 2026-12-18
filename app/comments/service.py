from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository as auth_repository
from app.comments import repository
from app.comments.models import Comment
from app.comments.schemas import CommentCountOut, CommentOut, CommentRequest
from app.core import clock
from app.core.exceptions import ForbiddenError, RateLimitedError
from app.core.schemas import ItemsData, ListData, PageOut, UserRefOut, total_pages

_COMMENTS_PER_MINUTE = 20


async def list_comments(session: AsyncSession, user_id: UUID, signal_id: UUID, page: int, size: int) -> ListData[CommentOut]:
    """기사의 댓글 한 페이지"""
    await repository.ensure_signal(session, signal_id)
    comments = await repository.list_comments(session, signal_id, (page - 1) * size, size)
    total_items = (await repository.count_comments(session, [signal_id])).get(signal_id, 0)
    names = await auth_repository.list_user_names(session, [comment.author_id for comment in comments])
    return ListData(
        items=[_comment_out(comment, names[comment.author_id], user_id) for comment in comments],
        page=PageOut(page=page, size=size, total_items=total_items, total_pages=total_pages(total_items, size)),
    )


async def list_comment_counts(session: AsyncSession, signal_ids: list[UUID]) -> ItemsData[CommentCountOut]:
    """기사별 댓글 수, 없으면 0"""
    counts = await repository.count_comments(session, signal_ids)
    return ItemsData(
        items=[CommentCountOut(signal_id=signal_id, count=counts.get(signal_id, 0)) for signal_id in signal_ids]
    )


async def create_comment(session: AsyncSession, user_id: UUID, signal_id: UUID, request: CommentRequest) -> CommentOut:
    """로그인 사용자의 댓글 등록"""
    await repository.ensure_signal(session, signal_id)

    if await repository.count_comments_since(session, user_id, _a_minute_ago()) >= _COMMENTS_PER_MINUTE:
        raise RateLimitedError()

    author = await auth_repository.get_user(session, user_id)
    comment = await repository.save_comment(session, signal_id, author.id, request.content)
    return _comment_out(comment, author.name, user_id)


async def delete_comment(session: AsyncSession, user_id: UUID, comment_id: UUID) -> None:
    """본인 댓글 삭제"""
    comment = await repository.get_comment(session, comment_id)

    if comment.author_id != user_id:
        raise ForbiddenError()

    await repository.delete_comment(session, comment)
    return None


def _comment_out(comment: Comment, author_name: str, user_id: UUID) -> CommentOut:
    """댓글 응답과 내 것 여부"""
    return CommentOut(
        comment_id=comment.id,
        author=UserRefOut(user_id=comment.author_id, name=author_name),
        content=comment.content,
        created_at=comment.created_at,
        mine=comment.author_id == user_id,
    )


def _a_minute_ago() -> datetime:
    """분당 상한을 셀 기준 시각"""
    return clock.now_utc() - timedelta(minutes=1)
