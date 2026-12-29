"""The request Claude receives and how its reply is read, against a fake HTTP server."""

import json
from typing import Any

import httpx
import httpx2
import pytest

from rebate_rag.generate.llm import ClaudeClient, LLMError, OllamaClient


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


def ollama(handler: httpx.MockTransport) -> OllamaClient:
    return OllamaClient("local", "http://localhost:11434", "max", 8192, 100, 1, transport=handler)


def ollama_reply(content: str, done_reason: str = "stop") -> httpx.MockTransport:
    reply = {"message": {"content": content}, "done_reason": done_reason, "prompt_eval_count": 9}
    return httpx.MockTransport(lambda request: httpx.Response(200, json=reply))


def test_ollama_request_and_parsed_reply() -> None:
    seen: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        content = json.dumps({"answer": "Yes [1].", "citations": [1], "answerable": True})
        return httpx.Response(200, json={"message": {"content": content}, "done_reason": "stop"})

    result = ollama(httpx.MockTransport(handle)).generate("rules", "question")
    assert result.output.citations == [1]
    [body] = seen
    assert body["messages"][0] == {"role": "system", "content": "rules"}
    assert body["format"]["required"] == ["answer", "citations", "answerable"]
    assert (body["think"], body["options"]["num_ctx"]) == ("high", 8192)


@pytest.mark.parametrize(
    "transport",
    [
        ollama_reply("not json"),
        ollama_reply("{}", done_reason="length"),
        httpx.MockTransport(lambda request: httpx.Response(404, text="model not found")),
    ],
)
def test_ollama_bad_replies_are_errors(transport: httpx.MockTransport) -> None:
    with pytest.raises(LLMError):
        ollama(transport).generate("rules", "question")
