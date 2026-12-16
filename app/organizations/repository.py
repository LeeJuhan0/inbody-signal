from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.organizations.enums import DepartmentSource
from app.organizations.models import OrganizationDepartment


def list_departments(session: Session, organization_ids: list[UUID]) -> list[OrganizationDepartment]:
    """기관들에 저장된 담당 부서"""
    if not organization_ids:
        return []
    statement = select(OrganizationDepartment).where(OrganizationDepartment.organization_id.in_(organization_ids))
    return list(session.scalars(statement))


def save_user_department(
    session: Session, organization_id: UUID, facility_type: str, name: str, phone: str | None, user_id: UUID
) -> OrganizationDepartment:
    """담당자가 적은 부서 저장, 있으면 덮어씀"""
    statement = select(OrganizationDepartment).where(
        OrganizationDepartment.organization_id == organization_id,
        OrganizationDepartment.facility_type == facility_type,
        OrganizationDepartment.source == DepartmentSource.USER_INPUT,
    )
    department = session.scalars(statement).one_or_none()
    if department is None:
        department = OrganizationDepartment(
            organization_id=organization_id, facility_type=facility_type, source=DepartmentSource.USER_INPUT
        )
        session.add(department)
    department.dept_name = name
    department.dept_phone = phone
    department.updated_by_id = user_id
    session.flush()
    return department
