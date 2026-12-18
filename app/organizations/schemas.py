from typing import Annotated
from uuid import UUID

from pydantic import StringConstraints

from app.core.schemas import CamelModel

DepartmentKey = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F-]{36}:[A-Za-z]{0,30}$")]


class DepartmentRefOut(CamelModel):
    """부서 한 곳의 이름과 전화, 근거 공고"""

    name: str
    phone: str | None
    notice_no: str | None


class DepartmentsOut(CamelModel):
    """기관과 시설 유형의 출처별 담당 부서"""

    organization_id: UUID
    facility_type: str
    user_input: DepartmentRefOut | None
    past_notice: DepartmentRefOut | None
