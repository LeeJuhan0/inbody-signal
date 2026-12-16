from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.organizations.models import OrganizationDepartment


def list_departments(session: Session, organization_ids: list[UUID]) -> list[OrganizationDepartment]:
    """기관들에 저장된 담당 부서"""
    if not organization_ids:
        return []
    statement = select(OrganizationDepartment).where(OrganizationDepartment.organization_id.in_(organization_ids))
    return list(session.scalars(statement))
