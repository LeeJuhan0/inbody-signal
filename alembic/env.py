import importlib
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine

from app.core.config import get_settings
from app.core.orm import Base

fileConfig(context.config.config_file_name)

for _models_path in sorted(Path("app").glob("*/models.py")):
    importlib.import_module(f"app.{_models_path.parent.name}.models")


def run_migrations() -> None:
    """설정의 DB 주소로 마이그레이션 실행"""
    engine = create_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    return None


run_migrations()
