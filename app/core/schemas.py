from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """camelCase JSON 키 변환 공통 베이스"""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class ApiResponse[T](CamelModel):
    """성공 응답 봉투 traceId data"""

    trace_id: str
    data: T


class ErrorOut(CamelModel):
    """실패 응답 본문 code message details"""

    code: str
    message: str
    details: dict[str, str] | None = None


class ErrorResponse(CamelModel):
    """실패 응답 봉투 traceId error"""

    trace_id: str
    error: ErrorOut
