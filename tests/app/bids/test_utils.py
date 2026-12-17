import sqlite3
from datetime import date
from pathlib import Path

from app.bids import utils
from app.bids.enums import BidTiming, ProcurementStatus
from app.signals import utils as signals_utils

_SCHEMA = Path(__file__).resolve().parents[3] / "research" / "data" / "schema.sql"
_NOTICES = [
    ("N1-000", date(2026, 3, 2), "횡성 치유의 숲 체성분분석기 구입", "강원특별자치도 횡성군", None),
    ("N2-000", date(2026, 9, 1), "횡성군 보건소 신장체중계 구매", "강원특별자치도 횡성군 보건소", None),
    ("N3-000", date(2026, 1, 5), "체지방측정기 구입", "강원특별자치도", "강원특별자치도"),
]


def test_연구_데이터_79건의_조달_대조_결과가_연구_스크립트와_같다():
    source = sqlite3.connect(":memory:")
    source.row_factory = sqlite3.Row
    source.executescript(_SCHEMA.read_text(encoding="utf-8"))
    notices = [
        (row["bid_notice_no"], date.fromisoformat(row["notice_date"]), row["title"], row["demand_org"], row["notice_org"])
        for row in source.execute("SELECT * FROM bid_notice")
    ]

    different = []
    for row in source.execute("SELECT * FROM signal_eval"):
        values = signals_utils.research_eval_values(row)
        matches = utils.match_notices(
            values["org_name"], values["facility_type"], values["article_title"], values["published_at"], notices
        )
        if utils.summarize(matches)[0] != values["procurement_status"]:
            different.append(row["id"])

    assert different == []


def test_같은_기관_같은_시설의_발행일_이전_공고가_있으면_이미_발주됨이다():
    matches = utils.match_notices("강원특별자치도 횡성군", "healingForest", "횡성 치유의 숲 조성", date(2026, 7, 5), _NOTICES)

    assert matches == [
        ("N1-000", date(2026, 3, 2), BidTiming.BEFORE_PUBLISHED, "치유의 숲"),
        ("N2-000", date(2026, 9, 1), BidTiming.AFTER_PUBLISHED, ""),
    ]
    assert utils.summarize(matches) == (ProcurementStatus.ALREADY_ORDERED, date(2026, 3, 2), "N1-000")


def test_같은_시설_공고가_발행일_이후뿐이면_공고_게시됨이다():
    matches = utils.match_notices("강원특별자치도 횡성군", "healingForest", "횡성 치유의 숲 조성", date(2026, 1, 1), _NOTICES)

    assert utils.summarize(matches) == (ProcurementStatus.NOTICE_POSTED, date(2026, 3, 2), "N1-000")


def test_기관만_같으면_같은_기관의_다른_공고이고_시도_이름만_같으면_다른_기관이다():
    other_facility = utils.match_notices("강원특별자치도 횡성군", "welfareCenter", "노인복지관 개관", date(2026, 7, 5), _NOTICES[1:])
    other_org = utils.match_notices("강원특별자치도 평창군", "healingForest", "평창 치유의 숲", date(2026, 7, 5), _NOTICES)

    assert utils.summarize(other_facility) == (ProcurementStatus.OTHER_NOTICE_SAME_ORG, None, None)
    assert utils.summarize(other_org) == (ProcurementStatus.NOT_FOUND, None, None)


def test_기관을_읽지_못한_기사는_대조하지_않는다():
    assert utils.match_notices(None, "healingForest", "치유의 숲 조성", date(2026, 7, 5), _NOTICES) == []
