import importlib
from pathlib import Path

from sqlalchemy.orm import configure_mappers

for _models_path in sorted(Path(__file__).parent.glob("*/models.py")):
    importlib.import_module(f"app.{_models_path.parent.name}.models")
configure_mappers()
