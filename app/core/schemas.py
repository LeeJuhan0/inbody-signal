import math
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, BeforeValidator, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel, to_snake


class CamelModel(BaseModel):
    """camelCase JSON 키 변환 공통 베이스"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


def _camel_value(value: StrEnum) -> str:
    """enum 저장값을 camelCase 응답 값으로"""
    return to_camel(value.value)


CamelValue = PlainSerializer(_camel_value, return_type=str)


def _snake_value(value: object) -> object:
    """camelCase 요청 값을 enum 저장값으로"""
    return to_snake(value) if isinstance(value, str) and not isinstance(value, StrEnum) else value


SnakeInput = BeforeValidator(_snake_value)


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


class ItemsData[T](CamelModel):
    """페이지 없는 묶음 조회 응답 data"""

    items: list[T]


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


def total_pages(total_items: int, size: int) -> int:
    """전체 항목 수로 페이지 수 계산"""
    return math.ceil(total_items / size)
