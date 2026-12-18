from datetime import UTC, datetime
from uuid import UUID

import jwt

from app.auth import utils
from app.core.config import get_settings


def test_해시한_비밀번호는_같은_비밀번호로만_통과한다():
    password_hash = utils.hash_password("correct-horse-battery")

    matched = utils.verify_password(password_hash, "correct-horse-battery")
    mismatched = utils.verify_password(password_hash, "wrong-horse-battery")

    assert password_hash.startswith("$argon2id$")
    assert matched is True
    assert mismatched is False


def test_해시_형식이_아닌_값과_대조하면_통과하지_않는다():
    broken_hash = "not-a-hash"

    matched = utils.verify_password(broken_hash, "correct-horse-battery")

    assert matched is False


def test_사용이_중지된_계정은_접근이_허용되지_않는다():
    is_active = False

    allowed = utils.is_access_allowed(is_active)

    assert allowed is False


def test_Refresh_토큰_해시는_원문을_담지_않는_64자다():
    token = "refresh-token-value"

    token_hash = utils.hash_refresh_token(token)

    assert len(token_hash) == 64
    assert token not in token_hash
    assert token_hash == utils.hash_refresh_token(token)


def test_Access_토큰은_공개키로_검증되고_15분_뒤_만료된다():
    settings = get_settings()
    user_id = UUID("01940000-0000-7000-8000-000000000001")
    token_id = UUID("01940000-0000-7000-8000-000000000002")
    issued_at = datetime(2026, 12, 16, 9, 0, tzinfo=UTC)

    token = utils.issue_access_token(user_id, token_id, issued_at, settings.jwt_private_key, settings.jwt_key_id)

    claims = jwt.decode(token, settings.jwt_public_key, algorithms=["RS256"], options={"verify_exp": False})
    assert jwt.get_unverified_header(token)["kid"] == "test"
    assert claims == {
        "sub": str(user_id),
        "iat": int(issued_at.timestamp()),
        "exp": int(issued_at.timestamp()) + 900,
        "jti": str(token_id),
    }
