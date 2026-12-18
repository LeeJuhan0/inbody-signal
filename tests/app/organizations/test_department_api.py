from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.bids.models import BidNotice
from app.core import ids
from app.organizations.enums import DepartmentSource
from app.organizations.models import Organization, OrganizationDepartment
from tests import database

_URL = "/api/organizations/departments"
_NOTICE_NO = "R25BK00000001"


def _organization() -> UUID:
    """기관 하나와 근거 공고 하나 저장"""
    organization_id = ids.new_id()
    with database.transaction() as session:
        session.add(Organization(id=organization_id, name=f"예시시 {organization_id.hex[-6:]}"))
        session.merge(BidNotice(bid_notice_no=_NOTICE_NO, notice_date=date(2025, 3, 2), title="체성분분석기 구매"))
    return organization_id


def _department(organization_id: UUID, source: DepartmentSource, name: str, facility_type: str = "") -> None:
    """기관의 담당 부서 한 줄 저장"""
    is_past = source == DepartmentSource.PAST_NOTICE
    with database.transaction() as session:
        session.add(
            OrganizationDepartment(
                organization_id=organization_id,
                facility_type=facility_type,
                source=source,
                dept_name=name,
                dept_phone="063-000-0000",
                source_bid_notice_no=_NOTICE_NO if is_past else None,
            )
        )


def _item(client: TestClient, auth_headers: dict[str, str], organization_id: UUID, facility_type: str = "healingForest") -> dict:
    """기관과 시설 유형 하나로 조회한 부서"""
    response = client.get(_URL, params={"keys": [f"{organization_id}:{facility_type}"]}, headers=auth_headers)
    return response.json()["data"]["items"][0]


def test_부서_근거가_없으면_둘_다_null이고_이름을_지어내지_않는다(client: TestClient, auth_headers: dict[str, str]):
    organization_id = _organization()

    assert _item(client, auth_headers, organization_id) == {
        "organizationId": str(organization_id),
        "facilityType": "healingForest",
        "userInput": None,
        "pastNotice": None,
    }


def test_과거_공고의_부서는_근거_공고_번호와_함께_온다(client: TestClient, auth_headers: dict[str, str]):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.PAST_NOTICE, "산림녹지과")

    item = _item(client, auth_headers, organization_id)

    assert item["pastNotice"] == {"name": "산림녹지과", "phone": "063-000-0000", "noticeNo": _NOTICE_NO}
    assert item["userInput"] is None


def test_담당자가_적은_부서와_과거_공고의_부서를_나눠_준다(client: TestClient, auth_headers: dict[str, str]):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.PAST_NOTICE, "산림녹지과")
    _department(organization_id, DepartmentSource.USER_INPUT, "공원녹지과")

    item = _item(client, auth_headers, organization_id)

    assert item["userInput"] == {"name": "공원녹지과", "phone": "063-000-0000", "noticeNo": None}
    assert item["pastNotice"]["name"] == "산림녹지과"


def test_시설_유형이_같은_부서가_공통_부서보다_먼저다(client: TestClient, auth_headers: dict[str, str]):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.USER_INPUT, "공통 부서")
    _department(organization_id, DepartmentSource.USER_INPUT, "치유의숲 부서", facility_type="healingForest")
    _department(organization_id, DepartmentSource.PAST_NOTICE, "보건소 부서", facility_type="publicHealthCenter")

    item = _item(client, auth_headers, organization_id)

    assert (item["userInput"]["name"], item["pastNotice"]) == ("치유의숲 부서", None)
    assert _item(client, auth_headers, organization_id, "")["userInput"]["name"] == "공통 부서"


def test_다른_기관의_부서는_쓰지_않고_여러_키를_한_번에_받는다(client: TestClient, auth_headers: dict[str, str]):
    mine, other = _organization(), _organization()
    _department(other, DepartmentSource.USER_INPUT, "공원녹지과")

    keys = [f"{mine}:healingForest", f"{other}:healingForest"]
    items = client.get(_URL, params={"keys": keys}, headers=auth_headers).json()["data"]["items"]

    assert [(item["organizationId"], item["userInput"] is None) for item in items] == [(str(mine), True), (str(other), False)]


def test_키_형식이_틀리면_400이고_토큰이_없으면_401이다(client: TestClient, auth_headers: dict[str, str]):
    for params in ({}, {"keys": ["기관"]}, {"keys": [f"{ids.new_id()}"]}):
        assert client.get(_URL, params=params, headers=auth_headers).status_code == 400
    assert client.get(_URL, params={"keys": [f"{ids.new_id()}:"]}).status_code == 401
