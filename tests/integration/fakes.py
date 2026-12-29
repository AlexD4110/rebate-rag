"""Offline stand-ins for the model, the network and the vector store."""

import hashlib
import math
import re

from rebate_rag.generate.llm import LLMResult, ModelAnswer
from rebate_rag.ingest.fetch import FetchError, FetchResult

DIMENSIONS = 256


class FakeEmbedder:
    """Deterministic bag of words: texts sharing words score higher."""

    model_name = "fake-embedder"

    def __init__(self) -> None:
        self.embedded: list[str] = []

    def token_spans(self, text: str) -> list[tuple[int, int]]:
        return [match.span() for match in re.finditer(r"\S+", text)]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.embedded += texts
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * DIMENSIONS
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            vector[int(hashlib.sha256(word.encode()).hexdigest(), 16) % DIMENSIONS] += 1
        length = math.sqrt(sum(value * value for value in vector)) or 1
        return [value / length for value in vector]


class FakeFetcher:
    def __init__(self, pages: dict[str, bytes]) -> None:
        self.pages = pages

    def fetch(self, url: str, etag: str | None, last_modified: str | None) -> FetchResult:
        if url not in self.pages:
            raise FetchError(f"{url}: 404")
        return FetchResult(content=self.pages[url], content_type="text/html")


class FakeLLM:
    def __init__(self, answer: ModelAnswer | None = None) -> None:
        self.answer = answer or ModelAnswer(answer="Yes [1].", citations=[1], answerable=True)
        self.prompts: list[str] = []

    def generate(self, system: str, user: str) -> LLMResult:
        self.prompts.append(user)
        return LLMResult(output=self.answer, model="fake", input_tokens=1, output_tokens=1)
