from uuid import UUID

from app.core import ids
from app.signals import utils

_BODY = "군은 ‘치유의 숲’을 조성한다.\n총사업비는 48억 원이다. 오는 8월 준공한다."


def _raw(**values: object) -> dict[str, object]:
    """요약과 주제 유형만 있는 모델 출력에 값을 덧붙인다"""
    return {"topic_type": "planning", "summary": "요약 한 줄.", **values}


def test_따옴표_모양과_공백만_다른_문장은_본문의_표기로_남긴다():
    _, chunks, _ = utils.clean_extraction(_raw(need_sentence="군은 '치유의 숲'을  조성한다."), _BODY)

    assert chunks["need"] == "군은 ‘치유의 숲’을 조성한다."


def test_본문에_없는_문장과_근거_없는_부서는_버린다():
    values, chunks, _ = utils.clean_extraction(
        _raw(timeline_sentence="내년 3월 문을 연다.", dept_name="산림과", dept_evidence="산림과가 맡는다."), _BODY
    )

    assert "timeline" not in chunks
    assert (values["dept_name"], values["dept_evidence"]) == (None, None)


def test_날짜로_읽지_못한_개소_시기와_범위_밖_값은_비운다():
    values, _, published_at = utils.clean_extraction(
        _raw(
            expected_open_text="곧",
            expected_open_date="2026-13-40",
            budget_stage=7,
            facility_type="swimmingPool",
            published_at="어제",
        ),
        _BODY,
    )

    assert (values["expected_open_text"], values["expected_open_date"]) == (None, None)
    assert (values["budget_stage"], values["facility_type"], published_at) == (None, None, None)


def test_참고_사례는_칸별_최대_유사도의_합이_큰_순이고_없는_칸은_0점이다():
    near, half, far = (UUID(int=number) for number in (1, 2, 3))
    query = {"summary": [1.0, 0.0], "need": [0.0, 1.0]}
    candidates = {far: [[-1.0, 0.0]], half: [[1.0, 0.0]], near: [[1.0, 0.0], [0.0, 1.0]]}

    assert utils.rank_similar_cases(query, candidates, 2) == [near, half]


def test_칸_수가_달라도_겹치는_칸이_같으면_중복이고_기준_아래면_아니다():
    same, partial, other = ids.new_id(), ids.new_id(), ids.new_id()
    query = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]

    assert utils.nearest_duplicate(query, {same: [[1.0, 0.0, 0.0]], other: [[0.0, 0.0, 1.0]]}) == same
    assert utils.nearest_duplicate(query, {partial: [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]]}) is None
    assert utils.nearest_duplicate(query, {}) is None
    assert utils.nearest_duplicate([], {same: [[1.0, 0.0, 0.0]]}) is None


def test_제목의_단계_낱말은_띄어쓰기를_무시하고_찾는다():
    assert utils.is_stage_in_title("전주 학산 치유의 숲 첫삽")
    assert utils.is_stage_in_title("순천 건강생활지원센터, 21일 시범운영 시작")
    assert not utils.is_stage_in_title("평창 치유의 숲 이용객 만족도 96.5점")
