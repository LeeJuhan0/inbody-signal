from datetime import date

import pytest

from app.auth.models import User
from app.bids.enums import ProcurementStatus
from app.bids.models import SignalProcurement
from app.deals.models import Deal
from app.signals import utils
from app.signals.enums import LoweredReason, Tier, TopicType
from app.signals.models import Signal, SignalAnalysis, SignalRestore, TierJudgment

_TODAY = date(2026, 7, 6)
_PUBLISHED = date(2026, 7, 5)


def _signal(
    topic_type: TopicType | None = TopicType.PLANNING,
    open_date: date | None = date(2026, 8, 31),
    procurement_status: ProcurementStatus = ProcurementStatus.NOT_FOUND,
    is_claimed: bool = False,
    is_restored: bool = False,
) -> Signal:
    """판정에 쓰는 관계만 채운 기사"""
    return Signal(
        title="치유의 숲 조성",
        published_at=_PUBLISHED,
        analysis=SignalAnalysis(topic_type=topic_type, expected_open_date=open_date),
        procurement=SignalProcurement(status=procurement_status, first_notice_date=date(2026, 5, 2)),
        deal=Deal(owner=User(name="홍길동")) if is_claimed else None,
        restore=SignalRestore() if is_restored else None,
    )


def _judge(signal: Signal) -> TierJudgment:
    """기준일과 6개월 기준값으로 판정"""
    return signal.judge_tier(_TODAY, 6)


def test_주제가_기타면_무관으로_내려간다():
    judgment = _judge(_signal(topic_type=TopicType.OTHER))

    assert judgment == TierJudgment(Tier.LOWERED, LoweredReason.IRRELEVANT, "무관: 주제 유형이 기타")


def test_되돌린_기사는_주제가_기타여도_내려가지_않는다():
    judgment = _judge(_signal(topic_type=TopicType.OTHER, is_restored=True))

    assert judgment.tier == Tier.NOW
    assert judgment.lowered_reason is None


def test_발행일_이전에_같은_시설_공고가_있으면_이미_발주됨으로_내려간다():
    judgment = _judge(_signal(procurement_status=ProcurementStatus.ALREADY_ORDERED))

    assert judgment == TierJudgment(Tier.LOWERED, LoweredReason.ALREADY_ORDERED, "이미 발주됨: 공고 2026-05-02")


@pytest.mark.parametrize("status", [ProcurementStatus.NOTICE_POSTED, ProcurementStatus.OTHER_NOTICE_SAME_ORG])
def test_발행_뒤_공고나_같은_기관의_다른_공고는_단계를_바꾸지_않는다(status: ProcurementStatus):
    judgment = _judge(_signal(procurement_status=status))

    assert judgment.tier == Tier.NOW


def test_주제가_운영이면_사후_기사로_내려간다():
    judgment = _judge(_signal(topic_type=TopicType.OPERATING))

    assert judgment == TierJudgment(Tier.LOWERED, LoweredReason.POST_OPENING, "사후 기사: 운영/이용")


def test_담당자가_있으면_지켜보기이고_문구에_담당자_이름이_나온다():
    judgment = _judge(_signal(is_claimed=True))

    assert judgment == TierJudgment(Tier.WATCH, None, "담당자 지정됨: 홍길동")


def test_개소_알림_기사는_내려가지_않고_지켜보기다():
    judgment = _judge(_signal(topic_type=TopicType.OPENING))

    assert judgment == TierJudgment(Tier.WATCH, None, "개소 직후: 개소 알림 기사")


def test_예상_개소일이_지났으면_지켜보기다():
    judgment = _judge(_signal(open_date=date(2026, 5, 31)))

    assert judgment == TierJudgment(Tier.WATCH, None, "개소일 지남: 예상 개소일 2026-05-31")


def test_예상_개소일이_6개월_이내면_지금_연락이고_남은_날이_나온다():
    judgment = _judge(_signal(open_date=date(2026, 8, 31)))

    assert judgment == TierJudgment(Tier.NOW, None, "개소 예정 2026-08-31(56일 남음), 담당자 없음")


@pytest.mark.parametrize(
    ("open_date", "tier"),
    [
        (date(2026, 7, 6), Tier.NOW),
        (date(2027, 1, 6), Tier.NOW),
        (date(2027, 1, 7), Tier.WATCH),
        (date(2026, 7, 5), Tier.WATCH),
    ],
)
def test_6개월_경계의_당일까지가_지금_연락이다(open_date: date, tier: Tier):
    judgment = _judge(_signal(open_date=open_date))

    assert judgment.tier == tier


def test_예상_개소일이_6개월보다_멀면_지켜보기다():
    judgment = _judge(_signal(open_date=date(2027, 3, 1)))

    assert judgment == TierJudgment(Tier.WATCH, None, "개소 예정까지 6개월 넘게 남음")


def test_기사에_시기가_없으면_지켜보기다():
    judgment = _judge(_signal(open_date=None))

    assert judgment == TierJudgment(Tier.WATCH, None, "기사에 시기 없음")


def test_기준값을_바꾸면_지금_연락의_범위가_바뀐다():
    signal = _signal(open_date=date(2026, 10, 30))

    assert signal.judge_tier(_TODAY, 6).tier == Tier.NOW
    assert signal.judge_tier(_TODAY, 3).tier == Tier.WATCH


@pytest.mark.parametrize(
    ("signal", "reason"),
    [
        (_signal(topic_type=TopicType.OTHER, procurement_status=ProcurementStatus.ALREADY_ORDERED), LoweredReason.IRRELEVANT),
        (_signal(topic_type=TopicType.OPERATING, procurement_status=ProcurementStatus.ALREADY_ORDERED), LoweredReason.ALREADY_ORDERED),
        (_signal(topic_type=TopicType.OPENING, procurement_status=ProcurementStatus.ALREADY_ORDERED), LoweredReason.ALREADY_ORDERED),
        (_signal(topic_type=TopicType.OPERATING, is_claimed=True), LoweredReason.POST_OPENING),
    ],
)
def test_여러_조건이_맞으면_위에_있는_규칙이_이긴다(signal: Signal, reason: LoweredReason):
    judgment = _judge(signal)

    assert judgment.lowered_reason == reason


@pytest.mark.parametrize("topic_type", [TopicType.OPENING, TopicType.PLANNING])
def test_담당자가_있으면_개소_알림이나_지난_개소일보다_담당자_문구가_먼저다(topic_type: TopicType):
    judgment = _judge(_signal(topic_type=topic_type, open_date=date(2026, 5, 31), is_claimed=True))

    assert judgment.reason == "담당자 지정됨: 홍길동"


def test_분석이_없는_기사는_시기_없음으로_지켜보기다():
    judgment = Signal(title="분석 전", published_at=_PUBLISHED).judge_tier(_TODAY, 6)

    assert judgment == TierJudgment(Tier.WATCH, None, "기사에 시기 없음")


@pytest.mark.parametrize(
    ("day", "months", "expected"),
    [
        (date(2026, 7, 6), 6, date(2027, 1, 6)),
        (date(2026, 8, 31), 6, date(2027, 2, 28)),
        (date(2027, 8, 31), 6, date(2028, 2, 29)),
        (date(2026, 12, 15), 1, date(2027, 1, 15)),
    ],
)
def test_달을_더할_때_없는_날짜는_그_달_말일로_맞춘다(day: date, months: int, expected: date):
    assert utils.add_months(day, months) == expected
