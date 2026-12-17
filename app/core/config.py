from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """환경변수에서 읽는 실행 설정"""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", hide_input_in_errors=True)

    database_url: str
    database_pool_size: int = 5
    jwt_private_key: str
    jwt_public_key: str
    jwt_key_id: str
    allowed_origins: str
    now_window_months: int = 6
    stale_days: int = 30
    minutes_per_article: int = 10


@lru_cache
def get_settings() -> Settings:
    """실행 설정 전역 싱글턴"""
    return Settings()
