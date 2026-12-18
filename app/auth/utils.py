import hashlib
from datetime import datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=14)
JWT_ALGORITHM = "RS256"

LOGIN_ID_MAX_LENGTH = 50
NAME_MAX_LENGTH = 50
PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128

_PASSWORD_HASHER = PasswordHasher()


def invalid_account_field(login_id: str, name: str, password: str) -> str | None:
    """길이 규칙을 어긴 첫 필드 이름"""
    if not 1 <= len(login_id) <= LOGIN_ID_MAX_LENGTH:
        return "loginId"

    if not 1 <= len(name) <= NAME_MAX_LENGTH:
        return "name"

    if not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        return "password"

    return None


def hash_password(password: str) -> str:
    """비밀번호 argon2id 해시 생성"""
    return _PASSWORD_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """비밀번호와 저장된 해시 대조"""
    try:
        return _PASSWORD_HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def is_access_allowed(is_active: bool) -> bool:
    """접근 허용 판정 계정 사용 여부"""
    return is_active


def is_origin_allowed(origin: str | None, allowed_origins: str) -> bool:
    """Origin 헤더 허용 목록 대조, 없으면 통과"""
    return origin is None or origin in {allowed.strip() for allowed in allowed_origins.split(",")}


def hash_refresh_token(token: str) -> str:
    """Refresh 토큰 저장용 SHA-256 해시"""
    return hashlib.sha256(token.encode()).hexdigest()


def issue_access_token(user_id: UUID, token_id: UUID, issued_at: datetime, private_key: str, key_id: str) -> str:
    """Access 토큰 RS256 서명 발급"""
    claims = {
        "sub": str(user_id),
        "iat": issued_at,
        "exp": issued_at + ACCESS_TOKEN_TTL,
        "jti": str(token_id),
    }
    return jwt.encode(claims, private_key, algorithm=JWT_ALGORITHM, headers={"kid": key_id})


def read_access_token_subject(token: str, public_key: str) -> UUID:
    """Access 토큰 서명 만료 검증 후 사용자 id"""
    claims = jwt.decode(token, public_key, algorithms=[JWT_ALGORITHM], options={"require": ["sub", "exp"]})
    return UUID(claims["sub"])


def first_email(emails: list[str | None]) -> str | None:
    """로그인 수단 가운데 처음 있는 이메일"""
    return next((email for email in emails if email), None)
