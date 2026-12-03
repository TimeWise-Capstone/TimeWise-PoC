"""Builds the FA4 resource ranking strategy once per process.

TIMEWISE_RESOURCE_RANKING picks the strategy:

* hybrid (default): semantic embeddings blended with keyword matching
* keyword: transparent keyword matching only

The embedding model loads on the first recommendation request, not at
startup, so tests and endpoints that never rank resources do not pay
for it. If the model cannot load, ranking falls back to keywords.
"""

import logging
import os
import threading
from collections.abc import Callable

from app.application.ports.text_embedder import TextEmbedder
from app.application.resources.embedding_ranking import (
    EmbeddingRankingStrategy,
)
from app.application.resources.hybrid_ranking import HybridRankingStrategy
from app.application.resources.ranking import (
    KeywordRankingStrategy,
    RankingStrategy,
)


RANKING_MODE_ENV = "TIMEWISE_RESOURCE_RANKING"
DEFAULT_RANKING_MODE = "hybrid"

logger = logging.getLogger(__name__)


def _load_fastembed() -> TextEmbedder:
    from app.infrastructure.fastembed_embedder import FastEmbedTextEmbedder

    return FastEmbedTextEmbedder()


class ResourceRankingManager:
    """Create the ranking strategy lazily and reuse it."""

    def __init__(
        self,
        embedder_factory: Callable[[], TextEmbedder] = _load_fastembed,
    ) -> None:
        self._embedder_factory = embedder_factory
        self._strategy: RankingStrategy | None = None
        self._lock = threading.Lock()

    def get_strategy(self) -> RankingStrategy:
        # Sync endpoints run in a thread pool, so two first requests
        # could arrive together. The lock makes the model load once.
        if self._strategy is None:
            with self._lock:
                if self._strategy is None:
                    self._strategy = self._build()

        return self._strategy

    def _build(self) -> RankingStrategy:
        mode = os.environ.get(RANKING_MODE_ENV, DEFAULT_RANKING_MODE)
        mode = mode.strip().lower()

        if mode == "keyword":
            return KeywordRankingStrategy()

        if mode != "hybrid":
            logger.warning(
                "Unknown %s value %r; using keyword ranking.",
                RANKING_MODE_ENV,
                mode,
            )
            return KeywordRankingStrategy()

        try:
            embedder = self._embedder_factory()
        except Exception:
            logger.exception(
                "Embedding model failed to load; using keyword ranking."
            )
            return KeywordRankingStrategy()

        return HybridRankingStrategy(EmbeddingRankingStrategy(embedder))
