from collections.abc import Callable
from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from app.bids.models import BidNotice
from app.clients import postgres
from app.core import ids
from app.organizations.enums import DepartmentSource
from app.organizations.models import Organization, OrganizationDepartment
from app.signals.enums import EvalLabel
from app.signals.models import SignalEval

_URL = "/api/signals"
_NOTICE_NO = "R25BK00000001"


def _organization() -> UUID:
    """기관 하나와 근거 공고 하나 저장"""
    organization_id = ids.new_id()
    with postgres.transaction() as session:
        session.add(Organization(id=organization_id, name="예시시"))
        session.add(
            BidNotice(
                bid_notice_no=_NOTICE_NO,
                notice_date=date(2025, 3, 2),
                title="체성분분석기 구매",
                notice_url="https://g2b.example.com/past",
            )
        )
    return organization_id


def _department(organization_id: UUID, source: DepartmentSource, name: str, facility_type: str = "") -> None:
    """기관의 담당 부서 한 줄 저장"""
    is_past = source == DepartmentSource.PAST_NOTICE
    with postgres.transaction() as session:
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


def _past_case(facility_type: str, budget_krw: int | None) -> None:
    """공고 예산이 있는 과거 사례 한 건 저장"""
    notice_no = f"R24BK{ids.new_id().hex[-8:]}"
    with postgres.transaction() as session:
        session.add(BidNotice(bid_notice_no=notice_no, notice_date=date(2024, 6, 1), title="구매", budget_krw=budget_krw))
        session.add(
            SignalEval(
                article_url=f"https://news.example.com/{notice_no}",
                article_title="과거 기사",
                published_at=date(2024, 5, 1),
                org_name="다른시",
                facility_type=facility_type,
                label=EvalLabel.POSITIVE,
                bid_notice_no=notice_no,
                confirmed_at=date(2026, 12, 16),
            )
        )


def _card(client: TestClient, auth_headers: dict[str, str]) -> dict:
    """지금 연락 탭의 첫 카드"""
    return client.get(_URL, headers=auth_headers).json()["data"]["items"][0]


def test_부서_근거가_없으면_미확인이고_이름을_지어내지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    make_signal(organization_id=_organization())

    department = _card(client, auth_headers)["department"]

    assert department == {"name": None, "source": "unknown", "evidence": None, "phone": None, "sourceUrl": None}


def test_과거_공고의_부서는_공고명과_링크가_근거로_온다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.PAST_NOTICE, "산림녹지과")
    make_signal(organization_id=organization_id)

    department = _card(client, auth_headers)["department"]

    assert department == {
        "name": "산림녹지과",
        "source": "pastNotice",
        "evidence": "체성분분석기 구매",
        "phone": "063-000-0000",
        "sourceUrl": "https://g2b.example.com/past",
    }


def test_기사에_적힌_부서가_과거_공고의_부서보다_먼저다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.PAST_NOTICE, "산림녹지과")
    make_signal(organization_id=organization_id, article_dept_name="산림과")

    department = _card(client, auth_headers)["department"]

    assert department == {
        "name": "산림과",
        "source": "article",
        "evidence": "산림과가 사업을 맡는다.",
        "phone": None,
        "sourceUrl": None,
    }


def test_담당자가_고쳐_적은_부서가_기사와_과거_공고보다_먼저다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.PAST_NOTICE, "산림녹지과")
    _department(organization_id, DepartmentSource.USER_INPUT, "공원녹지과")
    make_signal(organization_id=organization_id, article_dept_name="산림과")

    department = _card(client, auth_headers)["department"]

    assert department["name"] == "공원녹지과"
    assert department["source"] == "userInput"
    assert department["phone"] == "063-000-0000"


def test_시설_유형이_같은_부서가_공통_부서보다_먼저다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    organization_id = _organization()
    _department(organization_id, DepartmentSource.USER_INPUT, "공통 부서")
    _department(organization_id, DepartmentSource.USER_INPUT, "치유의숲 부서", facility_type="healingForest")
    _department(organization_id, DepartmentSource.PAST_NOTICE, "보건소 부서", facility_type="publicHealthCenter")
    make_signal(organization_id=organization_id)

    assert _card(client, auth_headers)["department"]["name"] == "치유의숲 부서"


def test_다른_기관의_부서는_쓰지_않는다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    _department(_organization(), DepartmentSource.USER_INPUT, "공원녹지과")
    make_signal()

    assert _card(client, auth_headers)["department"]["source"] == "unknown"


def test_금액_범위는_같은_시설_유형의_과거_공고_예산에서_낸다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    for budget_krw in (47_000_000, 94_955_000, 62_000_000, None):
        _past_case("healingForest", budget_krw)
    _past_case("publicHealthCenter", 5_000_000)
    make_signal()

    price_range = _card(client, auth_headers)["priceRange"]

    assert price_range == {"minKrw": 47_000_000, "maxKrw": 94_955_000, "caseCount": 3}


def test_같은_시설_유형의_과거_사례가_없으면_금액_범위는_null이다(
    client: TestClient, auth_headers: dict[str, str], make_signal: Callable[..., UUID]
):
    _past_case("publicHealthCenter", 5_000_000)
    make_signal()

    assert _card(client, auth_headers)["priceRange"] is None
