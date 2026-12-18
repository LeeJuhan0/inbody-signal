from uuid import UUID

from sqlalchemy import ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core import ids
from app.core.orm import Base, enum_type
from app.organizations.enums import DepartmentSource


class Organization(Base):
    """수요 기관 대표 이름"""

    __tablename__ = "organizations"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    name: Mapped[str] = mapped_column(String(100), unique=True)


class OrganizationAlias(Base):
    """기관 표기를 한 기관으로 묶는 별칭"""

    __tablename__ = "organization_aliases"

    alias: Mapped[str] = mapped_column(String(100), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"), index=True)


class OrganizationDepartment(Base):
    """기관과 시설 유형별 담당 부서"""

    __tablename__ = "organization_departments"
    __table_args__ = (UniqueConstraint("organization_id", "facility_type", "source"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=ids.new_id)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    facility_type: Mapped[str] = mapped_column(String(30), default="")
    source: Mapped[DepartmentSource] = mapped_column(enum_type(DepartmentSource, "department_source"))
    dept_name: Mapped[str] = mapped_column(String(100))
    dept_phone: Mapped[str | None] = mapped_column(String(30))
    source_bid_notice_no: Mapped[str | None] = mapped_column(ForeignKey("bid_notices.bid_notice_no"))
    updated_by_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))

    def fill(self, name: str | None, phone: str | None, user_id: UUID) -> None:
        """담당자가 적은 부서 이름과 전화, 적은 사람 기록"""
        self.dept_name = name
        self.dept_phone = phone
        self.updated_by_id = user_id

