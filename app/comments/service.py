from collections import Counter
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import repository as auth_repository
from app.comments import repository
from app.comments.schemas import CommentCountOut, CommentOut, CommentRequest
from app.core import clock
from app.core.exceptions import ForbiddenError, RateLimitedError
from app.core.schemas import ItemsData, ListData

_COMMENTS_PER_MINUTE = 20


async def list_comments(session: AsyncSession, user_id: UUID, signal_id: UUID, page: int, size: int) -> ListData[CommentOut]:
    """기사의 댓글 한 페이지"""
    await repository.ensure_signal(session, signal_id)
    comments = await repository.list_comments(session, signal_id, (page - 1) * size, size)
    total_items = await repository.count_comments(session, signal_id)
    authors = await auth_repository.list_users(session, [comment.author_id for comment in comments])
    names = {author.id: author.name for author in authors}
    items = [CommentOut.of(comment, names[comment.author_id], user_id) for comment in comments]
    return ListData.of(items, page, size, total_items)


async def list_comment_counts(session: AsyncSession, signal_ids: list[UUID]) -> ItemsData[CommentCountOut]:
    """기사별 댓글 수, 없으면 0"""
    counts = Counter(comment.signal_id for comment in await repository.list_comments_of_signals(session, signal_ids))
    return ItemsData.of([CommentCountOut.of(signal_id, counts[signal_id]) for signal_id in signal_ids])


async def create_comment(session: AsyncSession, user_id: UUID, signal_id: UUID, request: CommentRequest) -> CommentOut:
    """로그인 사용자의 댓글 등록"""
    await repository.ensure_signal(session, signal_id)

    if await repository.count_comments_since(session, user_id, _a_minute_ago()) >= _COMMENTS_PER_MINUTE:
        raise RateLimitedError()

    author = await auth_repository.get_user(session, user_id)
    comment = await repository.save_comment(session, signal_id, author.id, request.content)
    return CommentOut.of(comment, author.name, user_id)


async def delete_comment(session: AsyncSession, user_id: UUID, comment_id: UUID) -> None:
    """본인 댓글 삭제"""
    comment = await repository.get_comment(session, comment_id)

    if comment.author_id != user_id:
        raise ForbiddenError()

    await repository.delete_comment(session, comment)
    return None


def _a_minute_ago() -> datetime:
    """분당 상한을 셀 기준 시각"""
    return clock.now_utc() - timedelta(minutes=1)
