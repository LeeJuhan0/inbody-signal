import asyncio
import sys

import pytest
from sqlalchemy import select

from app.signals.models import SimEval
from scripts import evaluate_similarity, import_research_dataset
from tests import database


def test_연구_데이터_79건으로_평가하면_한_행이_쌓이고_문서의_수치와_가깝다(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    monkeypatch.setattr(sys, "argv", ["import_research_dataset"])
    asyncio.run(import_research_dataset.main())

    asyncio.run(evaluate_similarity.main())

    with database.transaction() as session:
        run = session.scalars(select(SimEval)).one()
    assert (run.n_train, run.n_test, run.embedding_model) == (55, 24, "amazon.titan-embed-text-v2:0")
    assert run.accuracy == pytest.approx(0.531, abs=0.03)
    assert run.positive_precision == pytest.approx(0.359, abs=0.05)
    assert run.positive_recall == pytest.approx(0.396, abs=0.05)
    assert "학습 55 / 평가 24" in capsys.readouterr().out


def test_평가_데이터가_적으면_평가하지_않고_행도_쌓지_않는다(capsys: pytest.CaptureFixture[str]):
    asyncio.run(evaluate_similarity.main())

    with database.transaction() as session:
        assert session.scalars(select(SimEval)).all() == []
    assert "평가하지 않았습니다" in capsys.readouterr().out
