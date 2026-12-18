from datetime import datetime
from uuid import UUID

from sqlalchemy import column, func, select, table
from sqlalchemy.ext.asyncio import AsyncSession

from app.comments.exceptions import CommentNotFoundError, SignalNotFoundError
from app.comments.models import Comment


async def ensure_signal(session: AsyncSession, signal_id: UUID) -> None:
    """댓글이 달릴 기사가 있는지 확인, 없으면 예외"""
    statement = select(column("id")).select_from(table("signals")).where(column("id") == signal_id)

    if (await session.execute(statement)).first() is None:
        raise SignalNotFoundError()

    return None


async def count_comments(session: AsyncSession, signal_id: UUID) -> int:
    """기사 한 건의 댓글 수"""
    return await session.scalar(select(func.count()).select_from(Comment).where(Comment.signal_id == signal_id)) or 0


async def list_comments_of_signals(session: AsyncSession, signal_ids: list[UUID]) -> list[Comment]:
    """기사들에 달린 댓글 전부"""
    return list(await session.scalars(select(Comment).where(Comment.signal_id.in_(signal_ids))))


async def list_comments(session: AsyncSession, signal_id: UUID, offset: int, limit: int) -> list[Comment]:
    """기사의 댓글을 오래된 순으로 한 페이지"""
    statement = (
        select(Comment)
        .where(Comment.signal_id == signal_id)
        .order_by(Comment.created_at, Comment.id)
        .offset(offset)
        .limit(limit)
    )
    return list(await session.scalars(statement))


async def get_comment(session: AsyncSession, comment_id: UUID) -> Comment:
    """id로 댓글 조회, 없으면 예외"""
    comment = await session.get(Comment, comment_id)

    if comment is None:
        raise CommentNotFoundError()

    return comment


async def save_comment(session: AsyncSession, signal_id: UUID, author_id: UUID, content: str) -> Comment:
    """댓글 저장 후 id와 시각 확정"""
    comment = Comment(signal_id=signal_id, author_id=author_id, content=content)
    session.add(comment)
    await session.flush()
    return comment


async def delete_comment(session: AsyncSession, comment: Comment) -> None:
    """댓글 행 삭제"""
    await session.delete(comment)
    return None


async def count_comments_since(session: AsyncSession, author_id: UUID, since: datetime) -> int:
    """사용자가 그 시각 뒤에 단 댓글 수"""
    statement = select(func.count()).where(Comment.author_id == author_id, Comment.created_at > since)
    return await session.scalar(statement) or 0
