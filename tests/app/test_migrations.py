import subprocess
import sys
from pathlib import Path


def test_명령줄에서_마이그레이션을_끝까지_올릴_수_있다():
    command = [str(Path(sys.executable).parent / "alembic"), "upgrade", "head"]

    result = subprocess.run(command, capture_output=True, text=True, check=False)

    assert result.returncode == 0, result.stderr
