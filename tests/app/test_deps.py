from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import deps
from app.auth.models import User
from app.core import handlers
from app.core.exceptions import DomainError
from tests import database


def _app() -> FastAPI:
    """세션을 받아 사용자를 쓰는 견본 앱"""
    app = FastAPI()
    handlers.register(app)

    @app.post("/users")
    async def _create(session: deps.DbSession, fail: bool = False) -> dict[str, int]:
        """사용자 저장 뒤 요청에 따라 실패"""
        session.add(User(name="홍길동"))
        await session.flush()
        if fail:
            raise DomainError(status_code=409, code="CONFLICT", message="충돌")
        return {"visibleToOthers": _user_count()}

    return app


def _user_count() -> int:
    """다른 트랜잭션에서 본 사용자 수"""
    with database.transaction() as session:
        return session.scalar(select(func.count()).select_from(User)) or 0


def test_핸들러가_정상으로_끝나면_요청의_쓰기를_커밋한다():
    response = TestClient(_app()).post("/users")

    assert response.status_code == 200
    assert response.json() == {"visibleToOthers": 0}
    assert _user_count() == 1


def test_핸들러에서_예외가_나면_요청의_쓰기를_롤백한다():
    response = TestClient(_app()).post("/users", params={"fail": True})

    assert response.status_code == 409
    assert _user_count() == 0
