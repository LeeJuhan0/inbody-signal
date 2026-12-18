from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.schemas import ItemsData
from app.organizations import repository, utils
from app.organizations.enums import DepartmentSource
from app.organizations.models import OrganizationDepartment
from app.organizations.schemas import DepartmentRefOut, DepartmentsOut


async def list_departments(session: AsyncSession, keys: list[str]) -> ItemsData[DepartmentsOut]:
    """기관과 시설 유형별 담당자 입력 부서와 과거 공고 부서"""
    pairs = [(UUID(organization_id), facility_type) for organization_id, _, facility_type in map(_split, keys)]
    departments = await repository.list_departments(session, [organization_id for organization_id, _ in pairs])
    return ItemsData(
        items=[
            DepartmentsOut(
                organization_id=organization_id,
                facility_type=facility_type,
                user_input=_ref_out(
                    utils.pick_department(departments, organization_id, facility_type, DepartmentSource.USER_INPUT)
                ),
                past_notice=_ref_out(
                    utils.pick_department(departments, organization_id, facility_type, DepartmentSource.PAST_NOTICE)
                ),
            )
            for organization_id, facility_type in pairs
        ]
    )


def _split(key: str) -> tuple[str, str, str]:
    """기관 id 와 시설 유형으로 나눈 조회 키"""
    return key.partition(":")


def _ref_out(department: OrganizationDepartment | None) -> DepartmentRefOut | None:
    """고른 부서의 응답, 없으면 None"""
    if department is None:
        return None

    return DepartmentRefOut(
        name=department.dept_name, phone=department.dept_phone, notice_no=department.source_bid_notice_no
    )


async def save_user_department(
    session: AsyncSession, organization_id: UUID, facility_type: str, name: str, phone: str | None, user_id: UUID
) -> None:
    """담당자가 적은 부서를 기관과 시설 유형에 저장"""
    await repository.save_user_department(session, organization_id, facility_type, name, phone, user_id)
    return None


async def get_or_create_organization(session: AsyncSession, name: str) -> UUID:
    """표기가 같은 기관을 찾고 없으면 만들기"""
    return await repository.get_or_create_organization(session, name)
