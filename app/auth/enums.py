from enum import StrEnum


class UserRole(StrEnum):
    """사용자 권한 일반 관리자"""

    MEMBER = "member"
    ADMIN = "admin"


class IdentityProvider(StrEnum):
    """로그인 수단 종류 비밀번호 ERP"""

    PASSWORD = "password"
    ERP = "erp"
