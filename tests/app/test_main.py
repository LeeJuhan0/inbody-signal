import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.exceptions import DomainError
from app.main import create_app


def _client() -> TestClient:
    """검증용 경로를 붙인 테스트 클라이언트"""
    app = create_app()

    @app.get("/boom")
    def _boom() -> None:
        """도메인 예외 발생 경로"""
        raise DomainError(status_code=409, code="ALREADY_ASSIGNED", message="이미 담당자가 있습니다.")

    @app.get("/items/{item_id}")
    def _item(item_id: int) -> dict[str, int]:
        """경로 값 검증 경로"""
        return {"id": item_id}

    return TestClient(app)


def test_헬스체크는_저장소_없이_ok를_돌려준다():
    client = _client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_보낸_traceId를_응답_헤더로_돌려준다():
    client = _client()

    response = client.get("/health", headers={"X-Trace-Id": "abc-123"})

    assert response.headers["X-Trace-Id"] == "abc-123"


def test_형식이_틀린_traceId는_버리고_새로_만든다():
    client = _client()

    response = client.get("/health", headers={"X-Trace-Id": "bad id<script>"})

    assert response.headers["X-Trace-Id"] != "bad id<script>"
    assert len(response.headers["X-Trace-Id"]) == 32


def test_도메인_예외는_traceId와_error로_응답한다():
    client = _client()

    response = client.get("/boom", headers={"X-Trace-Id": "t-1"})

    assert response.status_code == 409
    assert response.json() == {
        "traceId": "t-1",
        "error": {"code": "ALREADY_ASSIGNED", "message": "이미 담당자가 있습니다.", "details": None},
    }


def test_요청_검증_실패는_400과_문제_필드로_응답한다():
    client = _client()

    response = client.get("/items/abc")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_REQUEST"
    assert response.json()["error"]["details"] == {"field": "item_id"}


def test_없는_경로는_같은_실패_형식의_404로_응답한다():
    client = _client()

    response = client.get("/nowhere")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert response.json()["traceId"] == response.headers["X-Trace-Id"]


def test_스웨거는_설정으로_켜지_않으면_열리지_않는다(monkeypatch: pytest.MonkeyPatch):
    client = TestClient(create_app())
    monkeypatch.setenv("DOCS_ENABLED", "false")
    get_settings.cache_clear()
    closed = [client.get(path).status_code for path in ("/docs", "/redoc", "/openapi.json")]
    monkeypatch.setenv("DOCS_ENABLED", "true")
    get_settings.cache_clear()
    opened = [client.get(path).status_code for path in ("/docs", "/openapi.json")]
    get_settings.cache_clear()

    assert closed == [404, 404, 404]
    assert opened == [200, 200]
