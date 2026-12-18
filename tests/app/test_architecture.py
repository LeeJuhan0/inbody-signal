import ast
import io
import re
import tokenize
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_DOMAINS = {"auth", "cases", "comments", "feed", "bids", "organizations", "deals", "inquiries", "admin"}
_DOMAIN_LEVELS = {
    "auth": 0,
    "organizations": 0,
    "comments": 1,
    "inquiries": 1,
    "bids": 1,
    "cases": 2,
    "feed": 3,
    "deals": 4,
    "admin": 5,
}
_LAYERS = {"router", "schemas", "service", "repository", "utils", "enums", "models", "exceptions"}
_FORBIDDEN_LAYERS = {
    "router": {"repository", "models"},
    "schemas": {"router", "service", "repository"},
    "service": {"router"},
    "repository": {"router", "service"},
    "utils": {"router", "service", "repository"},
    "models": {"router", "service", "repository", "schemas"},
    "enums": _LAYERS - {"enums"},
    "exceptions": _LAYERS - {"exceptions"},
}
_NO_CLIENTS = {"router", "schemas", "utils", "models", "enums", "exceptions"}
_NO_SQLALCHEMY = {"router", "schemas", "utils", "enums", "exceptions"}
_FUNCTION_ONLY = {"router", "service", "repository", "utils"}
_SESSION_IO = {"execute", "scalars", "scalar", "get", "flush", "delete", "refresh", "merge"}
_CLOCK_CALLS = {"now", "utcnow", "today"}
_SCHEMA_SUFFIXES = ("Request", "Out", "Data")
_HANGUL = re.compile(r"[가-힣]")
_READ_PREFIXES = ("get_", "list_", "find_", "count_", "sum_")


@dataclass(frozen=True)
class _Module:
    """검사 대상 파일 하나의 경로와 구문 트리"""

    parts: tuple[str, ...]
    source: str
    tree: ast.Module

    @property
    def name(self) -> str:
        """경로를 점으로 이은 표시 이름"""
        return "/".join(self.parts)

    @property
    def package(self) -> str:
        """app 바로 아래 패키지 이름"""
        return self.parts[1] if len(self.parts) > 2 else ""

    @property
    def layer(self) -> str:
        """도메인 패키지 안의 계층 이름"""
        stem = self.parts[-1].removesuffix(".py")
        return stem if self.package in _DOMAINS and stem in _LAYERS else ""


def _module(rel_path: str, source: str) -> _Module:
    """경로와 소스로 검사 대상 생성"""
    return _Module(parts=tuple(rel_path.split("/")), source=source, tree=ast.parse(source))


def _load(top: str) -> list[_Module]:
    """최상위 폴더 아래 파이썬 파일 전부 읽기"""
    paths = sorted((_ROOT / top).rglob("*.py"))
    return [_module(path.relative_to(_ROOT).as_posix(), path.read_text(encoding="utf-8")) for path in paths]


def _imported(module: _Module) -> Iterator[tuple[str, ast.alias, ast.stmt]]:
    """import 한 대상의 전체 이름과 노드 나열"""
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name, alias, node
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                yield f"{node.module}.{alias.name}", alias, node


def _functions(module: _Module) -> Iterator[ast.FunctionDef | ast.AsyncFunctionDef]:
    """모듈 안의 모든 함수 정의 나열"""
    for node in ast.walk(module.tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _classes(module: _Module) -> Iterator[ast.ClassDef]:
    """모듈 안의 모든 클래스 정의 나열"""
    for node in ast.walk(module.tree):
        if isinstance(node, ast.ClassDef):
            yield node


def _is_dunder(name: str) -> bool:
    """파이썬 특수 메서드 이름 여부"""
    return name.startswith("__") and name.endswith("__")


def _base_names(node: ast.ClassDef) -> set[str]:
    """클래스의 부모 이름 집합"""
    names = set()
    for base in node.bases:
        target = base.value if isinstance(base, ast.Subscript) else base
        names.add(target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", ""))
    return names


def _layer_direction(module: _Module) -> list[str]:
    """계층 의존 방향과 패키지 경계 위반"""
    found = []
    for target, _, node in _imported(module):
        parts = target.split(".")
        if parts[0] != "app" or len(parts) < 2:
            continue
        package = parts[1]
        layers = set(parts[2:]) & _LAYERS
        if module.package == "core" and package in _DOMAINS | {"clients"}:
            found.append(f"{module.name}:{node.lineno} core 가 {package} 를 가져옴")
        if module.package == "clients" and package in _DOMAINS:
            found.append(f"{module.name}:{node.lineno} clients 가 도메인 {package} 를 가져옴")
        is_postgres = parts[1:3] == ["clients", "postgres"]
        if module.parts[0] == "scripts" and ((package == "clients" and not is_postgres) or layers - {"service"}):
            found.append(f"{module.name}:{node.lineno} scripts 는 service 와 postgres.transaction 만 부른다")
        if module.layer == "service" and is_postgres:
            found.append(f"{module.name}:{node.lineno} service 는 트랜잭션을 열지 않고 세션을 인자로 받는다")
        if module.layer and package == "clients" and module.layer in _NO_CLIENTS:
            found.append(f"{module.name}:{node.lineno} {module.layer} 가 clients 를 가져옴")
        if module.layer and package in _DOMAINS and layers & _FORBIDDEN_LAYERS[module.layer]:
            found.append(f"{module.name}:{node.lineno} {module.layer} 가 {sorted(layers)} 를 가져옴")
    return found


def _domain_direction(module: _Module) -> list[str]:
    """도메인은 자기보다 아래 단계의 도메인만 가져온다, enums 는 예외"""
    if module.package not in _DOMAIN_LEVELS:
        return []

    found = []
    for target, _, node in _imported(module):
        parts = target.split(".")
        package = parts[1] if parts[0] == "app" and len(parts) > 1 else ""

        if package not in _DOMAIN_LEVELS or package == module.package or "enums" in parts[2:3]:
            continue

        if _DOMAIN_LEVELS[package] >= _DOMAIN_LEVELS[module.package]:
            found.append(f"{module.name}:{node.lineno} {module.package} 는 {package} 를 가져올 수 없다")
    return found


def _import_style(module: _Module) -> list[str]:
    """import 표기 규칙 위반"""
    found = []
    for node in ast.walk(module.tree):
        if isinstance(node, ast.Import) and len(node.names) > 1:
            found.append(f"{module.name}:{node.lineno} import 한 줄에 모듈 여러 개")
        if isinstance(node, ast.ImportFrom) and node.level > 0:
            found.append(f"{module.name}:{node.lineno} 상대 경로 import")
    for target, alias, node in _imported(module):
        parts = target.split(".")
        if alias.name == "*":
            found.append(f"{module.name}:{node.lineno} import *")
        if parts[0] == "app" and alias.name.startswith("_"):
            found.append(f"{module.name}:{node.lineno} 내부 이름 {alias.name} 을 가져옴")
        if len(parts) == 3 and parts[0] == "app" and parts[2] == "repository":
            other = parts[1]
            if other in _DOMAINS and other != module.package and alias.asname != f"{other}_repository":
                found.append(f"{module.name}:{node.lineno} 다른 도메인 repository 는 {other}_repository 별칭")
    return found


def _third_party(module: _Module) -> list[str]:
    """외부 라이브러리 사용 위치 위반"""
    found = []
    for target, alias, node in _imported(module):
        if target.split(".")[0] == "sqlalchemy" and module.layer in _NO_SQLALCHEMY:
            found.append(f"{module.name}:{node.lineno} {module.layer} 가 sqlalchemy 를 가져옴")
        if alias.name in {"create_engine", "sessionmaker"} and module.name != "app/clients/postgres.py":
            found.append(f"{module.name}:{node.lineno} 엔진과 세션은 clients/postgres.py 에서만 만든다")
        if alias.name == "HTTPException" and module.package != "core":
            found.append(f"{module.name}:{node.lineno} HTTPException 대신 DomainError 하위 예외")
    return found


def _forbidden_calls(module: _Module) -> list[str]:
    """현재 시각 조회와 커밋 호출 위반"""
    found = []
    awaited = {id(node.value) for node in ast.walk(module.tree) if isinstance(node, ast.Await)}
    for node in ast.walk(module.tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        receiver = node.func.value.id if isinstance(node.func.value, ast.Name) else None
        if receiver == "session" and node.func.attr in _SESSION_IO and id(node) not in awaited:
            found.append(f"{module.name}:{node.lineno} session.{node.func.attr} 는 await 로 부른다")
        if (receiver, node.func.attr) == ("time", "sleep"):
            found.append(f"{module.name}:{node.lineno} time.sleep 은 이벤트 루프를 막는다")
        if node.func.attr in _CLOCK_CALLS and module.name != "app/core/clock.py":
            found.append(f"{module.name}:{node.lineno} 현재 시각은 core/clock.py 의 now_utc 로만 읽는다")
        if node.func.attr == "commit" and module.name != "app/clients/postgres.py":
            found.append(f"{module.name}:{node.lineno} commit 은 postgres.transaction 이 한다")
    return found


def _definitions(module: _Module) -> list[str]:
    """함수와 클래스를 두는 위치 위반"""
    found = []
    for function in _functions(module):
        if module.layer == "router" and function.decorator_list and not isinstance(function, ast.AsyncFunctionDef):
            found.append(f"{module.name}:{function.lineno} router 의 엔드포인트는 async def")
    for node in _classes(module):
        if module.layer in _FUNCTION_ONLY and not node.name.startswith("_"):
            found.append(f"{module.name}:{node.lineno} {module.layer} 에 공개 클래스 {node.name}")
    return found


def _naming(module: _Module) -> list[str]:
    """계층별 클래스 이름과 부모 위반"""
    found = []
    for node in _classes(module):
        bases = _base_names(node)
        if module.layer == "schemas" and not node.name.endswith(_SCHEMA_SUFFIXES):
            found.append(f"{module.name}:{node.lineno} 스키마 이름은 Request, Out, Data 로 끝낸다")
        if module.layer == "schemas" and "BaseModel" in bases:
            found.append(f"{module.name}:{node.lineno} BaseModel 대신 CamelModel 상속")
        if module.layer == "exceptions" and not node.name.endswith("Error"):
            found.append(f"{module.name}:{node.lineno} 예외 이름은 Error 로 끝낸다")
        if module.layer == "enums" and "StrEnum" not in bases:
            found.append(f"{module.name}:{node.lineno} 구분값은 StrEnum")
        if module.layer == "models":
            found.extend(_table_name(module, node))
    return found


def _table_name(module: _Module, node: ast.ClassDef) -> list[str]:
    """엔티티 테이블 이름 복수형 위반"""
    for statement in node.body:
        if not isinstance(statement, ast.Assign) or not isinstance(statement.value, ast.Constant):
            continue
        if getattr(statement.targets[0], "id", "") == "__tablename__" and not str(statement.value.value).endswith("s"):
            return [f"{module.name}:{statement.lineno} 테이블 이름은 복수형"]
    return []


def _docstrings(module: _Module) -> list[str]:
    """주석과 docstring 규칙 위반"""
    found = []
    if ast.get_docstring(module.tree) is not None:
        found.append(f"{module.name}:1 모듈 docstring")
    for token in tokenize.generate_tokens(io.StringIO(module.source).readline):
        if token.type == tokenize.COMMENT:
            found.append(f"{module.name}:{token.start[0]} 주석 대신 한 줄 docstring")
    for node in [*_functions(module), *_classes(module)]:
        if _is_dunder(node.name):
            continue
        docstring = ast.get_docstring(node)
        if docstring is None:
            found.append(f"{module.name}:{node.lineno} {node.name} 에 docstring 없음")
        elif "\n" in docstring or not 3 <= len(docstring.split()) <= 10:
            found.append(f"{module.name}:{node.lineno} {node.name} 의 docstring 은 한 줄, 키워드 10개 이내")
    return found


def _type_hints(module: _Module) -> list[str]:
    """인자와 반환값 타입 표기 누락"""
    found = []
    for function in _functions(module):
        arguments = [*function.args.posonlyargs, *function.args.args, *function.args.kwonlyargs]
        for argument in arguments:
            if argument.annotation is None and argument.arg not in {"self", "cls"}:
                found.append(f"{module.name}:{function.lineno} {function.name} 의 인자 {argument.arg} 에 타입 없음")
        if function.returns is None and not _is_dunder(function.name):
            found.append(f"{module.name}:{function.lineno} {function.name} 에 반환 타입 없음")
    return found


def _test_names(module: _Module) -> list[str]:
    """테스트 위치와 한글 이름 위반"""
    found = []
    target = _ROOT.joinpath(*module.parts[1:-1])
    if not target.is_dir():
        found.append(f"{module.name} 는 대상과 같은 패키지 경로에 둔다")
    for function in _functions(module):
        if function.name.startswith("test_") and not _HANGUL.search(function.name):
            found.append(f"{module.name}:{function.lineno} 테스트 이름은 한글 문장")
    return found


def _root_name(node: ast.expr) -> str:
    """점으로 이어진 표현식의 맨 앞 이름"""
    while isinstance(node, ast.Attribute | ast.Subscript):
        node = node.value
    return node.id if isinstance(node, ast.Name) else ""


def _state_changes(module: _Module) -> list[str]:
    """엔티티 메서드 밖에서 객체의 값을 바꾸는 대입"""
    if not module.layer:
        return []

    found = []
    for node in ast.walk(module.tree):
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AugAssign | ast.AnnAssign) else []
        for target in targets:
            if isinstance(target, ast.Attribute) and not (module.layer == "models" and _root_name(target) == "self"):
                found.append(f"{module.name}:{node.lineno} 상태 변경은 엔티티의 메서드에서만 한다")
        is_setattr = isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "setattr"
        if is_setattr and not (module.layer == "models" and _root_name(node.args[0]) == "self"):
            found.append(f"{module.name}:{node.lineno} setattr 는 엔티티의 메서드에서 self 에만 쓴다")
    return found


def _aggregates(module: _Module) -> list[str]:
    """하위가 아닌 엔티티로 향하는 관계와 core 의 업무 엔티티"""
    found = []
    for node in ast.walk(module.tree):
        is_relationship = isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "relationship"
        if is_relationship and not any(keyword.arg == "cascade" for keyword in node.keywords):
            found.append(f"{module.name}:{node.lineno} relationship 은 cascade 를 건 하위 엔티티에만 둔다")
    for node in _classes(module):
        if module.package == "core" and _base_names(node) & {"Base", "StrEnum"}:
            found.append(f"{module.name}:{node.lineno} core 에는 엔티티와 업무 enum 을 두지 않는다")
    return found


def _context_calls(module: _Module) -> list[str]:
    """다른 도메인 repository 의 조회가 아닌 함수 호출"""
    found = []
    for node in ast.walk(module.tree):
        if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)):
            continue

        if node.value.id.endswith("_repository") and not node.attr.startswith(_READ_PREFIXES):
            found.append(f"{module.name}:{node.lineno} 다른 도메인의 쓰기는 그 도메인의 service 로 한다")
    return found


def _repository_operations(module: _Module) -> list[str]:
    """repository 안에서 파이썬으로 하는 계산과 정리"""
    if module.layer != "repository":
        return []

    found = []
    for node in ast.walk(module.tree):
        is_method = isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        if is_method and (_root_name(node.func) == "math" or node.func.attr in {"strip", "lower", "upper"}):
            found.append(f"{module.name}:{node.lineno} repository 는 값을 계산하거나 정리하지 않는다")
        is_comprehension = isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp)
        if is_comprehension and any(generator.ifs for generator in node.generators):
            found.append(f"{module.name}:{node.lineno} 조건은 SQL 의 where 로 건다")
    return found


_ENTITY_RETURN = re.compile(r"^(None|int|bool|(?!UUID\b|Any\b)[A-Z]\w*( \| None)?|list\[(?!UUID\b|Any\b)[A-Z]\w*\])$")
_RETURN_EXCEPTIONS = {"list_tier_facts", "get_tier_facts", "find_case_article", "list_eval_slot_similarities"}


def _repository_returns(module: _Module) -> list[str]:
    """repository 공개 함수의 엔티티 아닌 반환 타입"""
    if module.layer != "repository":
        return []

    return [
        f"{module.name}:{node.lineno} repository 는 엔티티, 엔티티 목록, int, bool, None 만 반환한다"
        for node in module.tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        and not node.name.startswith("_")
        and node.name not in _RETURN_EXCEPTIONS
        and not (node.returns and _ENTITY_RETURN.match(ast.unparse(node.returns)))
    ]


def _out_assembly(module: _Module) -> list[str]:
    """schemas 밖에서 응답 스키마를 키워드로 조립하는 호출"""
    if module.package not in _DOMAINS or module.layer == "schemas":
        return []

    found = []
    for node in ast.walk(module.tree):
        is_schema = isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id.endswith(("Out", "Data"))
        if is_schema and node.keywords:
            found.append(f"{module.name}:{node.lineno} 응답은 스키마의 of 나 model_validate 로 조립한다")
    return found


def _decorators(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[tuple[str, str]]:
    """데코레이터 이름과 mode 값을 위에서부터"""
    found = []
    for decorator in node.decorator_list:
        call = decorator if isinstance(decorator, ast.Call) else None
        name = _root_name(call.func if call else decorator)
        modes = [keyword.value.value for keyword in call.keywords if keyword.arg == "mode"] if call else []
        found.append((name, modes[0] if modes else ""))
    return found


def _validators(module: _Module) -> list[str]:
    """검증기와 computed_field 의 데코레이터 순서와 모드"""
    found = []
    for owner in _classes(module):
        for node in owner.body:
            if not isinstance(node, ast.FunctionDef):
                continue

            decorators = _decorators(node)
            names = [name for name, _ in decorators]
            modes = dict(decorators)
            where = f"{module.name}:{node.lineno}"
            if "field_validator" in names:
                mode = modes["field_validator"]
                if names[names.index("field_validator") + 1 :][:1] != ["classmethod"]:
                    found.append(f"{where} field_validator 바로 아래에 classmethod 를 쓴다")
                if mode in {"wrap", "plain", "after"}:
                    found.append(f"{where} field_validator 의 mode 는 적지 않거나 before 만 쓴다")
                if mode == "before" and module.package != "clients":
                    found.append(f"{where} before 검증기는 clients 의 스키마에만 둔다")
                if mode == "before" and ast.unparse(node.args.args[1].annotation or ast.Name("")) != "object":
                    found.append(f"{where} before 검증기의 인자 타입은 object 로 적는다")
            if "model_validator" in names and (modes["model_validator"] == "before") != ("classmethod" in names):
                found.append(f"{where} model_validator 는 before 일 때만 classmethod 를 붙인다")
            if "computed_field" in names:
                if names[names.index("computed_field") + 1 :][:1] != ["property"] or node.returns is None:
                    found.append(f"{where} computed_field 바로 아래에 property 를 쓰고 반환 타입을 적는다")
                if owner.name.endswith("Request") or "clock" in {_root_name(call.func) for call in ast.walk(node) if isinstance(call, ast.Call)}:
                    found.append(f"{where} computed_field 는 응답 스키마에서 같은 응답의 값만 쓴다")
    return found


_CODE_RULES: list[Callable[[_Module], list[str]]] = [
    _layer_direction,
    _domain_direction,
    _import_style,
    _third_party,
    _forbidden_calls,
    _definitions,
    _naming,
    _docstrings,
    _type_hints,
    _state_changes,
    _aggregates,
    _context_calls,
    _repository_operations,
    _repository_returns,
    _validators,
    _out_assembly,
]

_BAD_SAMPLES = [
    (_layer_direction, "app/feed/router.py", "from app.feed import repository\n"),
    (_layer_direction, "app/feed/utils.py", "from app.clients import postgres\n"),
    (_layer_direction, "app/core/handlers.py", "from app.feed import service\n"),
    (_layer_direction, "app/clients/g2b.py", "from app.bids import service\n"),
    (_layer_direction, "scripts/collect_bids.py", "from app.bids import repository\n"),
    (_layer_direction, "scripts/collect_bids.py", "from app.clients import g2b\n"),
    (_layer_direction, "app/feed/service.py", "from app.clients import postgres\n"),
    (_layer_direction, "app/feed/enums.py", "from app.feed import models\n"),
    (_domain_direction, "app/feed/models.py", "from app.deals.models import Deal\n"),
    (_domain_direction, "app/bids/service.py", "from app.feed import repository as feed_repository\n"),
    (_domain_direction, "app/comments/service.py", "from app.feed import repository as feed_repository\n"),
    (_domain_direction, "app/cases/repository.py", "from app.feed.models import Signal\n"),
    (_import_style, "app/feed/service.py", "import os, sys\n"),
    (_import_style, "app/feed/service.py", "from . import repository\n"),
    (_import_style, "app/feed/service.py", "from app.feed.repository import *\n"),
    (_import_style, "app/feed/service.py", "from app.feed.utils import _key\n"),
    (_import_style, "app/feed/service.py", "from app.bids import repository\n"),
    (_third_party, "app/feed/service.py", "from fastapi import HTTPException\n"),
    (_third_party, "app/feed/repository.py", "from sqlalchemy import create_engine\n"),
    (_third_party, "app/feed/schemas.py", "from sqlalchemy import select\n"),
    (_forbidden_calls, "app/feed/utils.py", "from datetime import datetime\nx = datetime.now()\n"),
    (_forbidden_calls, "app/feed/models.py", "from datetime import date\nx = date.today()\n"),
    (_forbidden_calls, "app/feed/repository.py", "def f(session: object) -> None:\n    session.commit()\n"),
    (_forbidden_calls, "app/feed/repository.py", "def f(session: object) -> None:\n    session.execute(1)\n"),
    (_forbidden_calls, "app/feed/service.py", "import time\nasync def f() -> None:\n    time.sleep(1)\n"),
    (_definitions, "app/feed/router.py", "@router.get('/x')\ndef get() -> None:\n    return None\n"),
    (_definitions, "app/feed/service.py", "class SignalService:\n    pass\n"),
    (_naming, "app/feed/schemas.py", "class SignalDto(CamelModel):\n    pass\n"),
    (_naming, "app/feed/schemas.py", "class SignalOut(BaseModel):\n    pass\n"),
    (_naming, "app/feed/exceptions.py", "class SignalNotFound(DomainError):\n    pass\n"),
    (_naming, "app/feed/enums.py", "class Tier(Enum):\n    NOW = 'now'\n"),
    (_naming, "app/feed/models.py", "class Signal(Base):\n    __tablename__ = 'signal'\n"),
    (_docstrings, "app/feed/utils.py", '"""모듈 설명"""\n'),
    (_docstrings, "app/feed/utils.py", "x = 1  # 설명\n"),
    (_docstrings, "app/feed/utils.py", "def f() -> int:\n    return 1\n"),
    (_docstrings, "app/feed/utils.py", 'def f() -> int:\n    """설명\n\n    Args: 없음\n    """\n    return 1\n'),
    (_type_hints, "app/feed/utils.py", "def f(x) -> int:\n    return 1\n"),
    (_type_hints, "app/feed/utils.py", "def f(x: int):\n    return 1\n"),
    (_state_changes, "app/deals/service.py", "def f(deal: object) -> None:\n    deal.stage = 1\n"),
    (_state_changes, "app/deals/repository.py", "def f(deal: object) -> None:\n    deal.version += 1\n"),
    (_state_changes, "app/deals/service.py", "def f(deal: object) -> None:\n    setattr(deal, 'stage', 1)\n"),
    (_state_changes, "app/deals/models.py", "class Deal(Base):\n    def f(self, other: object) -> None:\n        other.stage = 1\n"),
    (_aggregates, "app/deals/models.py", "class Deal(Base):\n    owner: Mapped[User] = relationship(lazy='raise')\n"),
    (_aggregates, "app/core/models.py", "class Signal(Base):\n    __tablename__ = 'signals'\n"),
    (_aggregates, "app/core/enums.py", "class Tier(StrEnum):\n    NOW = 'now'\n"),
    (_context_calls, "app/deals/service.py", "async def f() -> None:\n    await cases_repository.save_signal_eval(1)\n"),
    (_repository_operations, "app/feed/repository.py", "def f(keyword: str) -> str:\n    return keyword.strip()\n"),
    (_repository_returns, "app/feed/repository.py", "def list_names() -> dict[UUID, str]:\n    return {}\n"),
    (_repository_returns, "app/feed/repository.py", "def list_rows() -> list[tuple[Signal, str]]:\n    return []\n"),
    (_repository_returns, "app/feed/repository.py", "def get_id() -> UUID:\n    return UUID(int=0)\n"),
    (_repository_operations, "app/feed/repository.py", "import math\ndef f(total: int) -> int:\n    return math.ceil(total / 10)\n"),
    (_repository_operations, "app/feed/repository.py", "def f(rows: list[int]) -> list[int]:\n    return [row for row in rows if row]\n"),
    (_validators, "app/feed/schemas.py", "class XRequest(CamelModel):\n    @classmethod\n    @field_validator('memo')\n    def _f(cls, value: str) -> str:\n        return value\n"),
    (_validators, "app/feed/schemas.py", "class XRequest(CamelModel):\n    @field_validator('memo', mode='after')\n    @classmethod\n    def _f(cls, value: str) -> str:\n        return value\n"),
    (_validators, "app/feed/schemas.py", "class XRequest(CamelModel):\n    @field_validator('memo', mode='wrap')\n    @classmethod\n    def _f(cls, value: str) -> str:\n        return value\n"),
    (_validators, "app/feed/schemas.py", "class XRequest(CamelModel):\n    @field_validator('day', mode='before')\n    @classmethod\n    def _f(cls, value: object) -> object:\n        return value\n"),
    (_validators, "app/clients/g2b.py", "class XRow(BaseModel):\n    @field_validator('day', mode='before')\n    @classmethod\n    def _f(cls, value: str) -> object:\n        return value\n"),
    (_validators, "app/feed/schemas.py", "class XRequest(CamelModel):\n    @model_validator(mode='after')\n    @classmethod\n    def _f(cls, value: object) -> object:\n        return value\n"),
    (_validators, "app/feed/schemas.py", "class XOut(CamelModel):\n    @computed_field\n    def total(self) -> int:\n        return 1\n"),
    (_validators, "app/feed/schemas.py", "class XOut(CamelModel):\n    @computed_field\n    @property\n    def total(self):\n        return 1\n"),
    (_validators, "app/feed/schemas.py", "class XRequest(CamelModel):\n    @computed_field\n    @property\n    def total(self) -> int:\n        return 1\n"),
    (_out_assembly, "app/feed/service.py", "def f(signal: object) -> object:\n    return SignalOut(id=signal.id)\n"),
    (_out_assembly, "app/feed/router.py", "def f(page: int) -> object:\n    return FeedData(items=[], page=page)\n"),
    (_test_names, "tests/app/feed/test_utils.py", "def test_tier_now() -> None:\n    pass\n"),
    (_test_names, "tests/nowhere/test_utils.py", "def test_단계_판정() -> None:\n    pass\n"),
]


@pytest.mark.parametrize("rule", _CODE_RULES, ids=lambda rule: rule.__name__)
def test_앱_코드는_컨벤션과_계층_규칙을_지킨다(rule: Callable[[_Module], list[str]]):
    modules = [*_load("app"), *_load("scripts"), *_load("lambdas")]

    violations = [violation for module in modules for violation in rule(module)]

    assert len(modules) > 0
    assert violations == []


def test_테스트는_대상과_같은_경로에_두고_이름을_한글로_쓴다():
    modules = [module for module in _load("tests") if module.parts[-1].startswith("test_")]

    violations = [violation for module in modules for violation in _test_names(module)]

    assert len(modules) > 0
    assert violations == []


@pytest.mark.parametrize("rule,rel_path,source", _BAD_SAMPLES, ids=lambda value: getattr(value, "__name__", None))
def test_규칙은_위반한_코드를_잡아낸다(rule: Callable[[_Module], list[str]], rel_path: str, source: str):
    module = _module(rel_path, source)

    violations = rule(module)

    assert violations != []
