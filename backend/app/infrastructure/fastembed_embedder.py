"""TextEmbedder adapter that runs all-MiniLM-L6-v2 through fastembed.

fastembed runs the model with ONNX Runtime on the CPU, so there is no
PyTorch dependency. The model (about 90 MB) downloads on first use
into a gitignored cache folder. Text is embedded locally and never
sent to an external API.
"""

import os
from collections.abc import Sequence
from pathlib import Path


MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
CACHE_DIR_ENV = "TIMEWISE_MODEL_CACHE_DIR"
DEFAULT_CACHE_DIR = Path(__file__).resolve().parents[2] / ".model_cache"


class FastEmbedTextEmbedder:
    """Embed text with a local sentence-embedding model."""

    def __init__(
        self,
        model_name: str = MODEL_NAME,
        cache_dir: str | Path | None = None,
    ) -> None:
        # Imported here so the app can still start, and fall back to
        # keyword ranking, if fastembed is missing or the model fails.
        from fastembed import TextEmbedding

        directory = (
            cache_dir
            or os.environ.get(CACHE_DIR_ENV)
            or DEFAULT_CACHE_DIR
        )
        self._model = TextEmbedding(
            model_name=model_name,
            cache_dir=str(directory),
        )

    def embed(self, texts: Sequence[str]) -> list[Sequence[float]]:
        if not texts:
            return []

        return [vector.tolist() for vector in self._model.embed(list(texts))]
