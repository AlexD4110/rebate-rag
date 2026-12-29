from datetime import date
from typing import cast

from fastapi.testclient import TestClient

from app.main import create_app
from rebate_rag.generate.answerer import Answer
from rebate_rag.generate.llm import LLMError
from rebate_rag.limits import QuestionLimiter
from rebate_rag.service import AskRequest, Meta, ProgramsRequest, ProgramsResponse, Service


class FakeService:
    def question_limits(self) -> QuestionLimiter:
        return QuestionLimiter(per_minute=5, per_day=100)

    def meta(self) -> Meta:
        return Meta(last_refreshed=date(2026, 1, 1), income_bands=[], sample_questions=[])

    def utility_for_zip(self, zip_code: str) -> str:
        return "PGE"

    def find_programs(self, request: ProgramsRequest) -> ProgramsResponse:
        return ProgramsResponse(in_territory=True, programs=[])

    def ask(self, request: AskRequest) -> Answer:
        if request.question == "break":
            raise LLMError("no credentials: secret detail")
        return Answer(answerable=True, answer="<script>alert(1)</script> [1]")


client = TestClient(create_app(cast(Service, FakeService())))
FORM = {"zip": "94110", "utility": "PGE", "household_size": 3, "income_band": "x"}


def test_page_and_assets_are_served() -> None:
    assert "Rebate RAG" in client.get("/").text
    for name in ("styles.css", "app.js", "fonts/InstrumentSans.ttf"):
        assert client.get(f"/static/{name}").status_code == 200


def test_routes_return_the_service_answer() -> None:
    assert client.get("/api/meta").json()["last_refreshed"] == "2026-01-01"
    assert client.post("/api/utility", json={"zip": "94110"}).json() == {"utility": "PGE"}
    assert client.post("/api/programs", json=FORM).json() == {"in_territory": True, "programs": []}


def test_bad_input_is_rejected() -> None:
    assert client.post("/api/programs", json=FORM | {"zip": "1"}).status_code == 422
    assert client.post("/api/programs", json=FORM | {"household_size": 9}).status_code == 422


def test_ask_returns_the_answer_and_hides_error_details() -> None:
    ok = client.post("/api/ask", json={"question": "What is ESA?"})
    assert ok.json()["answer"].startswith("<script>")
    failed = client.post("/api/ask", json={"question": "break"})
    assert failed.status_code == 503 and "secret" not in failed.text
    assert client.post("/api/ask", json={"question": " "}).status_code == 422


def test_each_visitor_is_limited_by_the_address_the_proxy_saw() -> None:
    limited = TestClient(create_app(cast(Service, FakeService())))

    def ask(forwarded: str) -> int:
        headers = {"x-forwarded-for": forwarded}
        return limited.post("/api/ask", json={"question": "ESA?"}, headers=headers).status_code

    # A made-up first entry does not buy more questions.
    assert [ask(f"10.0.0.{n}, 203.0.113.7") for n in range(6)] == [200] * 5 + [429]
    assert ask("203.0.113.8") == 200


def test_limits_reset_by_minute_and_day() -> None:
    now = [86400.0]
    limiter = QuestionLimiter(per_minute=1, per_day=2, clock=lambda: now[0])
    assert limiter.allow("a") and not limiter.allow("a")
    now[0] += 60
    assert limiter.allow("a")
    assert not limiter.allow("b")  # the site's daily limit
    now[0] += 86400
    assert limiter.allow("b")
