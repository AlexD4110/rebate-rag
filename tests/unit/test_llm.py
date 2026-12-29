"""The request Claude receives and how its reply is read, against a fake HTTP server."""

import json
from typing import Any

import httpx2
import pytest

from rebate_rag.generate.llm import ClaudeClient, LLMError


def client(seen: list[dict[str, Any]], stop_reason: str = "end_turn") -> ClaudeClient:
    reply = {"answer": "Yes [1].", "citations": [1], "answerable": True}

    def handle(request: httpx2.Request) -> httpx2.Response:
        seen.append(json.loads(request.content) | {"beta": request.headers["anthropic-beta"]})
        return httpx2.Response(
            200,
            json={
                "id": "msg_1",
                "type": "message",
                "role": "assistant",
                "model": "test-model",
                "content": [{"type": "text", "text": json.dumps(reply)}],
                "stop_reason": stop_reason,
                "stop_sequence": None,
                "usage": {"input_tokens": 7, "output_tokens": 3},
            },
        )

    http = httpx2.Client(transport=httpx2.MockTransport(handle))
    return ClaudeClient("test-model", "low", 100, "test-key", http_client=http)


def test_request_and_parsed_reply() -> None:
    seen: list[dict[str, Any]] = []
    result = client(seen).generate("rules", "question")
    assert (result.output.citations, result.input_tokens) == ([1], 7)
    [body] = seen
    assert body["system"] == "rules"
    assert body["output_config"]["effort"] == "low"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert "server-side-fallback" in body["beta"]
    assert "temperature" not in body


def test_refusal_is_an_error() -> None:
    with pytest.raises(LLMError, match="refusal"):
        client([], stop_reason="refusal").generate("rules", "question")
