import hashlib
from datetime import datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

ACCESS_TOKEN_TTL = timedelta(minutes=15)
REFRESH_TOKEN_TTL = timedelta(days=14)
JWT_ALGORITHM = "RS256"

_PASSWORD_HASHER = PasswordHasher()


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
