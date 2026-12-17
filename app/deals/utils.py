from uuid import UUID

from app.auth.enums import UserRole


def can_see_private(viewer_id: UUID, viewer_role: UserRole, owner_id: UUID) -> bool:
    """연락처와 계약 금액을 볼 수 있는 담당자 본인 또는 관리자"""
    return viewer_id == owner_id or viewer_role == UserRole.ADMIN
