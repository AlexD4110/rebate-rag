"""A cross-encoder reads the question and a chunk together: slower than search, more precise."""

from functools import cached_property
from typing import Any, Protocol


class Reranker(Protocol):
    def score(self, question: str, texts: list[str]) -> list[float]: ...


class CrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
        self._name = model_name

    @cached_property
    def _model(self) -> Any:
        from sentence_transformers import CrossEncoder  # slow to import; only when used

        return CrossEncoder(self._name)

    def score(self, question: str, texts: list[str]) -> list[float]:
        scores = self._model.predict([(question, text) for text in texts], show_progress_bar=False)
        return [float(score) for score in scores]
