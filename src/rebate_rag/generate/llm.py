"""The language model behind a small interface."""

from typing import Any, Protocol

import anthropic
import httpx2
from pydantic import BaseModel, ValidationError

from rebate_rag.models import Record


class LLMError(Exception):
    """The model could not be reached or returned nothing usable."""


class ModelAnswer(BaseModel):
    answer: str
    citations: list[int]
    answerable: bool


class LLMResult(Record):
    output: ModelAnswer
    model: str
    input_tokens: int
    output_tokens: int


class LLMClient(Protocol):
    def generate(self, system: str, user: str) -> LLMResult: ...


class ClaudeClient:
    def __init__(
        self,
        model: str,
        effort: str,
        max_tokens: int,
        api_key: str | None,
        http_client: httpx2.Client | None = None,
    ) -> None:
        self._http_client = http_client
        self._model, self._effort, self._max_tokens = model, effort, max_tokens
        self._api_key = api_key

    def generate(self, system: str, user: str) -> LLMResult:
        try:
            # Without a key the SDK looks for its own credentials, such as `ant auth login`.
            client = anthropic.Anthropic(api_key=self._api_key, http_client=self._http_client)
            effort: Any = self._effort
            response = client.beta.messages.parse(
                model=self._model,
                max_tokens=self._max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=ModelAnswer,
                output_config={"effort": effort},
                # Retries a safety refusal on another model inside the same call.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except (anthropic.AnthropicError, ValidationError, TypeError) as error:
            # The SDK raises TypeError when it finds no credentials at all.
            raise LLMError(f"{type(error).__name__}: {error}") from error
        output = response.parsed_output
        if response.stop_reason != "end_turn" or output is None:
            raise LLMError(f"no usable answer: stop_reason {response.stop_reason}")
        return LLMResult(
            output=output,
            model=response.model,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
