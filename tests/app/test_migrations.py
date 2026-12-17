import importlib
import subprocess
import sys
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.clients import postgres
from app.core.orm import Base
from tests import database

_ALEMBIC = str(Path(sys.executable).parent / "alembic")


def _run(*arguments: str) -> subprocess.CompletedProcess[str]:
    """alembic 명령 실행 결과"""
    return subprocess.run([_ALEMBIC, *arguments], capture_output=True, text=True, check=False)


def test_명령줄에서_마이그레이션을_끝까지_올릴_수_있다():
    arguments = ("upgrade", "head")

    result = _run(*arguments)

    assert result.returncode == 0, result.stderr


def test_마이그레이션과_엔티티_선언이_일치한다():
    for path in sorted(Path("app").glob("*/models.py")):
        importlib.import_module(f"app.{path.parent.name}.models")

    with database.transaction() as session:
        differences = compare_metadata(MigrationContext.configure(session.connection()), Base.metadata)

    assert differences == []


def test_마이그레이션을_처음까지_내렸다가_다시_올릴_수_있다():
    down = _run("downgrade", "base")

    up = _run("upgrade", "head")
    postgres.reset()

    assert down.returncode == 0, down.stderr
    assert up.returncode == 0, up.stderr
