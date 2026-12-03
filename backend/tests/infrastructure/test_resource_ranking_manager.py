from collections.abc import Sequence

import pytest

from app.application.resources.hybrid_ranking import HybridRankingStrategy
from app.application.resources.ranking import KeywordRankingStrategy
from app.infrastructure.resource_ranking import (
    RANKING_MODE_ENV,
    ResourceRankingManager,
)


class FakeEmbedder:
    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
        return [[1.0] for _ in texts]


class CountingFactory:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> FakeEmbedder:
        self.calls += 1
        return FakeEmbedder()


def broken_factory() -> FakeEmbedder:
    raise RuntimeError("model download failed")


def test_hybrid_is_the_default(monkeypatch) -> None:
    monkeypatch.delenv(RANKING_MODE_ENV, raising=False)

    strategy = ResourceRankingManager(CountingFactory()).get_strategy()

    assert isinstance(strategy, HybridRankingStrategy)


def test_keyword_mode_never_loads_the_model(monkeypatch) -> None:
    monkeypatch.setenv(RANKING_MODE_ENV, "keyword")
    factory = CountingFactory()

    strategy = ResourceRankingManager(factory).get_strategy()

    assert isinstance(strategy, KeywordRankingStrategy)
    assert factory.calls == 0


def test_model_loads_once_and_is_reused(monkeypatch) -> None:
    monkeypatch.setenv(RANKING_MODE_ENV, "hybrid")
    factory = CountingFactory()
    manager = ResourceRankingManager(factory)

    first = manager.get_strategy()
    second = manager.get_strategy()

    assert first is second
    assert factory.calls == 1


def test_model_failure_falls_back_to_keyword(monkeypatch, caplog) -> None:
    monkeypatch.setenv(RANKING_MODE_ENV, "hybrid")

    strategy = ResourceRankingManager(broken_factory).get_strategy()

    assert isinstance(strategy, KeywordRankingStrategy)
    assert "using keyword ranking" in caplog.text


@pytest.mark.parametrize("value", ["semantic", ""])
def test_unknown_mode_falls_back_to_keyword(monkeypatch, value) -> None:
    monkeypatch.setenv(RANKING_MODE_ENV, value)
    factory = CountingFactory()

    strategy = ResourceRankingManager(factory).get_strategy()

    assert isinstance(strategy, KeywordRankingStrategy)
    assert factory.calls == 0
