from pathlib import Path

import pytest

from rebate_rag.generate.answerer import Answerer
from rebate_rag.generate.citations import CitationError, check_citations
from rebate_rag.generate.llm import ModelAnswer
from rebate_rag.generate.status import says_unavailable
from rebate_rag.ingest.manifest import load_manifest
from rebate_rag.retrieve.retriever import RetrievedChunk
from rebate_rag.router import asks_about_own_eligibility
from tests.integration.fakes import FakeLLM

CHUNK = RetrievedChunk(
    chunk_id="doc@1234abcd#0",
    doc_id="doc",
    text="Some <context>.",
    title="Doc",
    publisher="Pub",
    url="https://example.org/doc",
    fetched_on="2026-12-29",
    score=0.9,
)


def test_valid_citations_are_returned_in_order() -> None:
    assert check_citations("A [2]. B [1][2].", [1, 2], 2) == [2, 1]


@pytest.mark.parametrize(
    ("answer", "listed"),
    [
        ("No marker at all.", [1]),
        ("Out of range [3].", [3]),
        ("Zero [0].", [0]),
        ("Listed but invented [1].", [1, 9]),
    ],
)
def test_bad_citations_are_rejected(answer: str, listed: list[int]) -> None:
    with pytest.raises(CitationError):
        check_citations(answer, listed, 2)


def ask(output: ModelAnswer | None, chunks: list[RetrievedChunk] | None = None):  # type: ignore[no-untyped-def]
    llm = FakeLLM(output)
    answerer = Answerer(llm, "system", "v1", "https://example.org/fallback")
    return llm, answerer.answer("q", [CHUNK] if chunks is None else chunks)


@pytest.mark.parametrize(
    "output",
    [
        ModelAnswer(answer="Made up [4].", citations=[4], answerable=True),
        ModelAnswer(answer="Uncited.", citations=[], answerable=True),
        ModelAnswer(answer="I cannot tell.", citations=[], answerable=False),
    ],
)
def test_unsupported_answers_become_the_fallback(output: ModelAnswer) -> None:
    _, answer = ask(output)
    assert not answer.answerable
    assert answer.citations == []
    assert "don't know" in answer.answer
    assert answer.official_url == "https://example.org/doc"


def test_no_context_means_no_model_call() -> None:
    llm, answer = ask(None, chunks=[])
    assert not answer.answerable and llm.prompts == []
    assert answer.official_url == "https://example.org/fallback"


def test_source_without_a_status_shows_when_it_was_retrieved() -> None:
    _, answer = ask(None)
    assert answer.citations[0].date_text == "Retrieved December 29, 2026"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Am I eligible for ESA?", True),
        ("Do I qualify for CARE?", True),
        ("Who is eligible for ESA?", False),
    ],
)
def test_eligibility_questions_are_routed_to_the_form(question: str, expected: bool) -> None:
    assert asks_about_own_eligibility(question) is expected


def test_reserved_sources_add_a_notice_whatever_the_model_says() -> None:
    reserved = CHUNK.model_copy(
        update={"program_status": "fully_reserved", "status_as_of": "2026-02-24"}
    )
    output = ModelAnswer(answer="Yes, apply now [1][2].", citations=[1, 2], answerable=True)
    _, answer = ask(output, [reserved, reserved])
    assert answer.notices == ["Doc: funds fully reserved as of February 24, 2026."]


def test_only_single_program_pages_are_labeled_unavailable() -> None:
    """A status warns about everything on its page, so it must hold for the whole page."""
    rows = load_manifest(Path(__file__).parents[2] / "data/sources.yaml")
    unavailable = {r.doc_id for r in rows if r.program_status in ("fully_reserved", "closed")}
    assert unavailable == {
        "bayren-home-plus-measures",
        "bayren-home-sunset",
        "techclean-heehra-north-south-reserved",
        "techclean-heehra-rebates",
    }


RESERVED = {"program_status": "fully_reserved", "status_as_of": "2026-02-24"}


def test_a_status_claim_must_cite_words_that_state_it() -> None:
    table = CHUNK.model_copy(update=RESERVED | {"text": "Rebate amounts: $8,000."})
    statement = table.model_copy(update={"text": "Single-family rebates are **fully reserved**."})
    output = ModelAnswer(answer="It is fully reserved [1].", citations=[1], answerable=True)
    _, answer = ask(output, [table, statement])
    assert [c.n for c in answer.citations] == [2]
    assert answer.answer.startswith("Doc: funds are fully reserved as of February 24, 2026 [2].")
    _, supported = ask(output, [statement])
    assert supported.answer == "It is fully reserved [1]."


def test_a_status_claim_with_no_supporting_text_is_not_shown() -> None:
    table = CHUNK.model_copy(update=RESERVED)
    output = ModelAnswer(answer="It is fully reserved [1].", citations=[1], answerable=True)
    _, answer = ask(output, [table])
    assert not answer.answerable


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Rebates are fully reserved.", True),
        ("The program is no longer accepting reservations.", True),
        ("BayREN Officially Retires the Home+ Program", True),
        ("The application period is currently open.", False),
        ("Projects may be placed on a waitlist if oversubscribed.", False),
    ],
)
def test_unavailable_wording(text: str, expected: bool) -> None:
    assert says_unavailable(text) is expected
