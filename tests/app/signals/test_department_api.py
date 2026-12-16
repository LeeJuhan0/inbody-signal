from collections.abc import Callable
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.clients import postgres
from app.core import ids
from app.organizations.enums import DepartmentSource
from app.organizations.models import Organization, OrganizationDepartment

_BODY = {"name": "산림녹지과", "phone": "063-000-0000"}


def _url(signal_id: UUID) -> str:
    """기사의 담당 부서 주소"""
    return f"/api/signals/{signal_id}/department"


def _organization() -> UUID:
    """기관 하나 저장"""
    organization_id = ids.new_id()
    with postgres.transaction() as session:
        session.add(Organization(id=organization_id, name=f"예시시 {organization_id.hex[-6:]}"))
    return organization_id


def _saved() -> list[OrganizationDepartment]:
    """저장된 담당 부서 전부"""
    with postgres.transaction() as session:
        return list(session.scalars(select(OrganizationDepartment)))


def _card_department(client: TestClient, auth_headers: dict[str, str], title: str) -> dict:
    """피드에서 제목이 같은 카드의 부서"""
    items = client.get("/api/signals", headers=auth_headers).json()["data"]["items"]
    return next(item["department"] for item in items if item["title"] == title)


def test_부서를_적으면_담당자_입력으로_바뀐_부서가_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(organization_id=_organization(), article_dept_name="산림과")

    response = client.put(_url(signal_id), json=_BODY, headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["data"] == {
        "signalId": str(signal_id),
        "department": {
            "name": "산림녹지과",
            "source": "userInput",
            "evidence": None,
            "phone": "063-000-0000",
            "sourceUrl": None,
        },
    }


def test_누가_고쳤는지와_기관_시설_유형을_함께_저장한다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    token = auth_headers["Authorization"].removeprefix("Bearer ")
    me = UUID(jwt.decode(token, options={"verify_signature": False})["sub"])
    organization_id = _organization()

    client.put(_url(make_signal(organization_id=organization_id)), json=_BODY, headers=auth_headers)

    saved = _saved()[0]
    assert (saved.organization_id, saved.facility_type, saved.source) == (
        organization_id,
        "healingForest",
        DepartmentSource.USER_INPUT,
    )
    assert saved.updated_by_id == me


def test_같은_기관_같은_시설_유형의_다른_기사에도_고친_부서가_보인다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    organization_id = _organization()
    signal_id = make_signal(title="고친 기사", organization_id=organization_id)
    make_signal(title="같은 기관 다음 기사", organization_id=organization_id)
    make_signal(title="같은 기관 보건소 기사", organization_id=organization_id, facility_type="publicHealthCenter")
    make_signal(title="다른 기관 기사", organization_id=_organization())

    client.put(_url(signal_id), json=_BODY, headers=auth_headers)

    assert _card_department(client, auth_headers, "같은 기관 다음 기사")["name"] == "산림녹지과"
    assert _card_department(client, auth_headers, "같은 기관 보건소 기사")["source"] == "unknown"
    assert _card_department(client, auth_headers, "다른 기관 기사")["source"] == "unknown"


def test_다시_적으면_새_줄을_만들지_않고_덮어쓴다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    signal_id = make_signal(organization_id=_organization())
    client.put(_url(signal_id), json=_BODY, headers=auth_headers)

    response = client.put(_url(signal_id), json={"name": "공원녹지과"}, headers=auth_headers)

    assert response.json()["data"]["department"]["name"] == "공원녹지과"
    assert response.json()["data"]["department"]["phone"] is None
    assert [department.dept_name for department in _saved()] == ["공원녹지과"]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "name"),
        ({"name": "  "}, "name"),
        ({"name": "가" * 51}, "name"),
        ({"name": "산림과", "phone": "010-abcd-0000"}, "phone"),
        ({"name": "산림과", "phone": "0" * 21}, "phone"),
        ({"name": "산림과", "phone": "hong@example.com"}, "phone"),
    ],
)
def test_이름이_없거나_번호_형식이_틀리면_400이고_저장하지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID], body: dict, field: str
):
    response = client.put(_url(make_signal(organization_id=_organization())), json=body, headers=auth_headers)

    assert response.status_code == 400
    assert response.json()["error"]["details"] == {"field": field}
    assert _saved() == []


def test_기관을_찾지_못한_기사에는_적을_수_없다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    response = client.put(_url(make_signal()), json=_BODY, headers=auth_headers)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "ORGANIZATION_NOT_IDENTIFIED"
    assert _saved() == []


def test_없는_기사는_404다(client: TestClient, auth_headers: dict[str, str]):
    response = client.put(_url(ids.new_id()), json=_BODY, headers=auth_headers)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "SIGNAL_NOT_FOUND"


def test_토큰이_없으면_401이다(client: TestClient):
    assert client.put(_url(ids.new_id()), json=_BODY).status_code == 401
