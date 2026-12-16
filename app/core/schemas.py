from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """camelCase JSON 키 변환 공통 베이스"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


def _camel_value(value: StrEnum) -> str:
    """enum 저장값을 camelCase 응답 값으로"""
    return to_camel(value.value)


CamelValue = PlainSerializer(_camel_value, return_type=str)


class UserRefOut(CamelModel):
    """담당자나 작성자를 가리키는 사용자"""

    user_id: UUID
    name: str


class PageOut(CamelModel):
    """오프셋 페이지 정보"""

    page: int
    size: int
    total_items: int
    total_pages: int


class ListData[T](CamelModel):
    """목록 응답 data 항목과 페이지"""

    items: list[T]
    page: PageOut


class ApiResponse[T](CamelModel):
    """성공 응답 봉투 traceId data"""

    trace_id: str
    data: T


class ErrorOut(CamelModel):
    """실패 응답 본문 code message details"""

    code: str
    message: str
    details: dict[str, object] | None = None


class ErrorResponse(CamelModel):
    """실패 응답 봉투 traceId error"""

    trace_id: str
    error: ErrorOut
