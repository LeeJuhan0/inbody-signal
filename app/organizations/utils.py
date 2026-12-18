from uuid import UUID

from app.organizations.enums import DepartmentSource
from app.organizations.models import OrganizationDepartment

COMMON_FACILITY_TYPE = ""


def pick_department(
    departments: list[OrganizationDepartment],
    organization_id: UUID | None,
    facility_type: str | None,
    source: DepartmentSource,
) -> OrganizationDepartment | None:
    """기관과 출처가 같은 부서, 시설 유형 일치 우선"""
    candidates = [
        department
        for department in departments
        if department.organization_id == organization_id
        and department.source == source
        and department.facility_type in {facility_type, COMMON_FACILITY_TYPE}
    ]
    return min(candidates, key=lambda department: department.facility_type == COMMON_FACILITY_TYPE, default=None)


def normalize_org_name(name: str) -> str:
    """기관 표기에서 공백을 뺀 별칭"""
    return "".join(name.split())
