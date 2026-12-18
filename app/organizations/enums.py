from enum import StrEnum


class DepartmentSource(StrEnum):
    """담당 부서 출처 과거 공고 담당자 입력"""

    PAST_NOTICE = "past_notice"
    USER_INPUT = "user_input"
