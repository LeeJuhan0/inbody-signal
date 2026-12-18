from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.organizations.enums import DepartmentSource
from app.organizations import utils
from app.organizations.models import Organization, OrganizationAlias, OrganizationDepartment


async def list_departments(session: AsyncSession, organization_ids: list[UUID]) -> list[OrganizationDepartment]:
    """기관들에 저장된 담당 부서"""
    if not organization_ids:
        return []

    statement = select(OrganizationDepartment).where(OrganizationDepartment.organization_id.in_(organization_ids))
    return list(await session.scalars(statement))


async def save_user_department(
    session: AsyncSession, organization_id: UUID, facility_type: str, name: str, phone: str | None, user_id: UUID
) -> OrganizationDepartment:
    """담당자가 적은 부서 저장, 있으면 덮어씀"""
    statement = select(OrganizationDepartment).where(
        OrganizationDepartment.organization_id == organization_id,
        OrganizationDepartment.facility_type == facility_type,
        OrganizationDepartment.source == DepartmentSource.USER_INPUT,
    )
    department = (await session.scalars(statement)).one_or_none()

    if department is None:
        department = OrganizationDepartment(
            organization_id=organization_id, facility_type=facility_type, source=DepartmentSource.USER_INPUT
        )
        session.add(department)
    department.dept_name = name
    department.dept_phone = phone
    department.updated_by_id = user_id
    await session.flush()
    return department


async def get_or_create_organization(session: AsyncSession, name: str) -> UUID:
    """표기가 같은 기관을 찾고 없으면 만들기"""
    alias = utils.normalize_org_name(name)
    known_id = await session.scalar(select(OrganizationAlias.organization_id).where(OrganizationAlias.alias == alias))

    if known_id is not None:
        return known_id

    await session.execute(insert(Organization).values(name=name).on_conflict_do_nothing(index_elements=["name"]))
    organization_id = (await session.scalars(select(Organization.id).where(Organization.name == name))).one()
    await session.execute(
        insert(OrganizationAlias).values(alias=alias, organization_id=organization_id).on_conflict_do_nothing()
    )
    return organization_id
