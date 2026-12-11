"""Port for turning text into embedding vectors.

The FA4 embedding ranker depends on this interface instead of a
specific ML library, so the model can change and tests can use a
fake embedder.
"""

from collections.abc import Sequence
from typing import Protocol


class TextEmbedder(Protocol):
    """Turn each text into a fixed-length vector of floats."""

    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
        """Return one vector per text, in the same order."""
        ...
