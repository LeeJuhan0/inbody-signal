from typing import Annotated, Self
from uuid import UUID

from pydantic import StringConstraints

from app.core.schemas import CamelModel
from app.organizations.models import OrganizationDepartment

DepartmentKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F-]{36}:[A-Za-z]{0,30}$")]


class DepartmentRefOut(CamelModel):
    """부서 한 곳의 이름과 전화, 근거 공고"""

    name: str
    phone: str | None
    notice_no: str | None

    @classmethod
    def of(cls, department: OrganizationDepartment | None) -> Self | None:
        """고른 부서로 조립, 없으면 None"""
        if department is None:
            return None

        return cls(name=department.dept_name, phone=department.dept_phone, notice_no=department.source_bid_notice_no)


class DepartmentsOut(CamelModel):
    """기관과 시설 유형의 출처별 담당 부서"""

    organization_id: UUID
    facility_type: str
    user_input: DepartmentRefOut | None
    past_notice: DepartmentRefOut | None

    @classmethod
    def of(
        cls,
        organization_id: UUID,
        facility_type: str,
        user_input: OrganizationDepartment | None,
        past_notice: OrganizationDepartment | None,
    ) -> Self:
        """기관과 시설 유형, 출처별 부서로 조립"""
        return cls(
            organization_id=organization_id,
            facility_type=facility_type,
            user_input=DepartmentRefOut.of(user_input),
            past_notice=DepartmentRefOut.of(past_notice),
        )
