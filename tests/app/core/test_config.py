import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_설정을_읽지_못해도_오류_문구에_입력값이_없다(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("JWT_KEY_ID", "secret-value-for-test")

    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None)

    assert "secret-value-for-test" not in str(error.value)
    assert "input_value" not in str(error.value)
