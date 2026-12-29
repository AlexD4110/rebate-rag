"""Question plus retrieved chunks to a cited answer, or an honest "I don't know"."""

import logging
import time
from datetime import date

from pydantic import Field

from rebate_rag.generate.citations import CitationError, check_citations
from rebate_rag.generate.llm import LLMClient
from rebate_rag.generate.prompts import user_message
from rebate_rag.generate.status import says_unavailable
from rebate_rag.models import Record
from rebate_rag.retrieve.retriever import RetrievedChunk

log = logging.getLogger(__name__)
UNKNOWN = "I don't know. The program documents I have don't answer that."


class Citation(Record):
    n: int
    title: str
    publisher: str
    date_text: str
    page: int | None
    url: str | None


class Answer(Record):
    answerable: bool
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    official_url: str | None = None
    # Added by code, not the model: cited programs that have run out of money or ended.
    notices: list[str] = Field(default_factory=list)
    # True when the question belongs to the eligibility form, not to the documents.
    use_form: bool = False


class Answerer:
    def __init__(
        self, llm: LLMClient, system_prompt: str, prompt_version: str, fallback_url: str
    ) -> None:
        self._llm, self._system = llm, system_prompt
        self._version, self._fallback_url = prompt_version, fallback_url

    def answer(self, question: str, chunks: list[RetrievedChunk]) -> Answer:
        official = next((c.url for c in chunks if c.url), self._fallback_url)
        unknown = Answer(answerable=False, answer=UNKNOWN, official_url=official)
        if not chunks:
            return unknown
        started = time.perf_counter()
        result = self._llm.generate(self._system, user_message(question, chunks))
        log.info(
            "answer",
            extra={
                "prompt_version": self._version,
                "model": result.model,
                "chunk_ids": [chunk.chunk_id for chunk in chunks],
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "latency_seconds": round(time.perf_counter() - started, 3),
            },
        )
        output = result.output
        if not output.answerable:
            return unknown
        try:
            cited = check_citations(output.answer, output.citations, len(chunks))
        except CitationError as error:
            log.warning("citation_rejected", extra={"reason": str(error)})
            return unknown
        # A claim that something is gone must cite words that say so.
        if says_unavailable(output.answer) and not any(
            says_unavailable(chunks[n - 1].text) for n in cited
        ):
            log.warning("status_claim_unsupported", extra={"cited": cited})
            return _quoted_status(chunks) or unknown
        return Answer(
            answerable=True,
            answer=output.answer,
            citations=[_citation(n, chunks[n - 1]) for n in cited],
            official_url=chunks[cited[0] - 1].url,
            notices=_notices([chunks[n - 1] for n in cited]),
        )


def _quoted_status(chunks: list[RetrievedChunk]) -> Answer | None:
    """Code writes the answer from the status, citing a passage that states it."""
    words = {"fully_reserved": "funds are fully reserved", "closed": "the program is closed"}
    support: dict[str, tuple[int, RetrievedChunk]] = {}
    for number, chunk in enumerate(chunks, 1):
        if chunk.program_status in words and chunk.status_as_of and says_unavailable(chunk.text):
            support.setdefault(chunk.doc_id, (number, chunk))
    if not support:
        return None
    sentences = [
        f"{c.title}: {words[c.program_status or '']} as of {_long(c.status_as_of or '')} [{n}]."
        for n, c in support.values()
    ]
    return Answer(
        answerable=True,
        answer=" ".join(sentences) + " Read the source for which homes this covers.",
        citations=[_citation(n, c) for n, c in support.values()],
        official_url=next(iter(support.values()))[1].url,
        notices=_notices([c for _, c in support.values()]),
    )


def _notices(chunks: list[RetrievedChunk]) -> list[str]:
    words = {"fully_reserved": "funds fully reserved", "closed": "program closed"}
    found = [
        f"{chunk.title}: {words[chunk.program_status]} as of {_long(chunk.status_as_of)}."
        for chunk in chunks
        if chunk.program_status in words and chunk.status_as_of
    ]
    return list(dict.fromkeys(found))


def _long(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day:%B} {day.day}, {day.year}"


def _citation(number: int, chunk: RetrievedChunk) -> Citation:
    if chunk.status_as_of:
        date_text = f"Status as of {_long(chunk.status_as_of)}"
    else:
        date_text = f"Retrieved {_long(chunk.fetched_on)}"
    return Citation(
        n=number,
        title=chunk.title,
        publisher=chunk.publisher,
        date_text=date_text,
        page=chunk.page_start,
        url=chunk.url,
    )
