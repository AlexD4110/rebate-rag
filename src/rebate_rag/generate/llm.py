"""The language model behind a small interface."""

from typing import Any, Protocol

import anthropic
import httpx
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


class OllamaClient:
    """A model served by Ollama on this machine: free, and questions stay local."""

    def __init__(
        self,
        model: str,
        url: str,
        effort: str,
        context_tokens: int,
        max_tokens: int,
        timeout: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._model, self._url = model, url.rstrip("/")
        # Ollama's reasoning levels stop at "high".
        self._effort = "high" if effort in ("xhigh", "max") else effort
        self._options = {"temperature": 0, "num_ctx": context_tokens, "num_predict": max_tokens}
        self._timeout, self._transport = timeout, transport

    def generate(self, system: str, user: str) -> LLMResult:
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "format": ModelAnswer.model_json_schema(),
            "think": self._effort,
            "options": self._options,
            "stream": False,
        }
        try:
            # trust_env off: a proxy setting must not reroute a call to this machine.
            with httpx.Client(
                timeout=self._timeout, transport=self._transport, trust_env=False
            ) as client:
                response = client.post(f"{self._url}/api/chat", json=body)
            response.raise_for_status()
            reply = response.json()
            if reply.get("done_reason") != "stop":
                raise LLMError(f"no usable answer: done_reason {reply.get('done_reason')}")
            output = ModelAnswer.model_validate_json(reply["message"]["content"])
        except httpx.ConnectError as error:
            raise LLMError(f"Ollama is not running at {self._url}: `ollama serve`") from error
        except httpx.HTTPStatusError as error:
            detail = error.response.text[:200]
            raise LLMError(f"Ollama error {error.response.status_code}: {detail}") from error
        except (httpx.HTTPError, ValueError, KeyError) as error:
            raise LLMError(f"{type(error).__name__}: {error}") from error
        return LLMResult(
            output=output,
            model=reply.get("model", self._model),
            input_tokens=reply.get("prompt_eval_count", 0),
            output_tokens=reply.get("eval_count", 0),
        )


# gpt-oss on Groq can stop after its reasoning, and the request fails, unless JSON is asked for.
_JSON_ONLY = (
    "\nReply with one JSON object with the keys answer, citations and answerable, and nothing else."
    "\nInside the answer string, keep the source numbers in square brackets after each sentence,"
    ' for example {"answer": "The discount is 20% on gas bills [2].", "citations": [2],'
    ' "answerable": true}.'
)


class GroqClient:
    """An open model hosted by Groq, over its OpenAI-style HTTP API."""

    def __init__(
        self,
        model: str,
        url: str,
        effort: str,
        max_tokens: int,
        api_key: str | None,
        timeout: float,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._model, self._url = model, url.rstrip("/")
        # Groq's reasoning levels for gpt-oss stop at "high".
        self._effort = "high" if effort in ("xhigh", "max") else effort
        self._max_tokens, self._api_key = max_tokens, api_key
        self._timeout, self._transport = timeout, transport

    def generate(self, system: str, user: str) -> LLMResult:
        if not self._api_key:
            raise LLMError("GROQ_API_KEY is not set")
        # Strict mode only accepts objects that allow no other properties.
        schema = ModelAnswer.model_json_schema() | {"additionalProperties": False}
        body = {
            "model": self._model,
            "messages": [
                {"role": "system", "content": system + _JSON_ONLY},
                {"role": "user", "content": user},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "answer", "strict": True, "schema": schema},
            },
            "reasoning_effort": self._effort,
            "include_reasoning": False,
            "max_completion_tokens": self._max_tokens,
            "temperature": 0,
        }
        headers = {"Authorization": f"Bearer {self._api_key}"}
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                response = client.post(f"{self._url}/chat/completions", json=body, headers=headers)
            response.raise_for_status()
            reply = response.json()
            choice = reply["choices"][0]
            if choice["finish_reason"] != "stop":
                raise LLMError(f"no usable answer: finish_reason {choice['finish_reason']}")
            output = ModelAnswer.model_validate_json(choice["message"]["content"])
        except httpx.HTTPStatusError as error:
            detail = error.response.text[:200]
            raise LLMError(f"Groq error {error.response.status_code}: {detail}") from error
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMError(f"{type(error).__name__}: {error}") from error
        usage = reply.get("usage", {})
        return LLMResult(
            output=output,
            model=reply.get("model", self._model),
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
        )
