"""The one entry point for the web page, the CLI and the eval harness."""

from collections.abc import Callable
from datetime import date
from functools import cached_property
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints

from rebate_rag.config import IncomeBand, Settings, load_settings
from rebate_rag.generate.answerer import Answer, Answerer
from rebate_rag.generate.llm import ClaudeClient, GroqClient, LLMClient, OllamaClient
from rebate_rag.generate.prompts import load_prompt
from rebate_rag.index.catalog import Catalog, IngestRun
from rebate_rag.index.embedder import Embedder, SentenceTransformerEmbedder
from rebate_rag.index.vectors import ChromaStore, VectorStore
from rebate_rag.ingest.fetch import HttpFetcher
from rebate_rag.ingest.manifest import load_manifest
from rebate_rag.ingest.pipeline import Pipeline
from rebate_rag.limits import QuestionLimiter
from rebate_rag.logs import configure_logging
from rebate_rag.models import (
    Household,
    ProgramMatch,
    Record,
    Status,
    Utility,
    Verdict,
    ZipCode,
)
from rebate_rag.programs.eligibility import eligible_programs
from rebate_rag.programs.loader import load_programs
from rebate_rag.retrieve.rerank import CrossEncoderReranker, Reranker
from rebate_rag.retrieve.retriever import RetrievedChunk, Retriever
from rebate_rag.router import asks_about_own_eligibility

USE_THE_FORM = (
    "I can't tell you whether you qualify from a question. Use Find programs: enter your "
    "household details and it checks each program's published limits."
)


class ProgramsRequest(Record):
    zip: ZipCode
    utility: Utility
    household_size: int = Field(ge=1, le=8)
    income_band: str


class Link(Record):
    label: str
    url: str


class ProgramCard(Record):
    program_id: str
    name: str
    summary: str
    status: Status
    date_text: str
    verdict: Verdict
    reasons: list[str]
    link: Link


class ProgramsResponse(Record):
    in_territory: bool
    programs: list[ProgramCard]


class Meta(Record):
    last_refreshed: date
    income_bands: list[IncomeBand]
    sample_questions: list[str]


class AskRequest(Record):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
    utility: Utility = "PGE"


class IndexNotBuiltError(Exception):
    """Nothing has been ingested yet."""


class UnknownDocumentError(Exception):
    """No V1 manifest row has this doc_id."""


class UnknownIncomeBandError(Exception):
    """The request names an income band that is not configured."""


def build_llm(settings: Settings) -> LLMClient:
    models = settings.models
    if models.llm_provider == "ollama":
        return OllamaClient(
            models.ollama_model,
            models.ollama_url,
            models.llm_effort,
            models.ollama_context_tokens,
            models.ollama_max_tokens,
            models.ollama_timeout_seconds,
        )
    if models.llm_provider == "groq":
        groq_key = settings.groq_api_key
        return GroqClient(
            models.groq_model,
            models.groq_url,
            models.llm_effort,
            models.groq_max_tokens,
            groq_key.get_secret_value() if groq_key else None,
            models.groq_timeout_seconds,
        )
    key = settings.anthropic_api_key
    return ClaudeClient(
        models.llm,
        models.llm_effort,
        models.llm_max_tokens,
        key.get_secret_value() if key else None,
    )


class Service:
    def __init__(
        self,
        settings: Settings,
        root: Path,
        today: Callable[[], date] = date.today,
        llm: LLMClient | None = None,
        embedder: Embedder | None = None,
    ):
        self._settings, self._root = settings, root
        self._llm, self._embedder_override = llm, embedder
        self._finder = settings.finder
        self._today = today
        self._sources = load_manifest(root / settings.paths.sources)
        self._data = load_programs(
            root / settings.paths.programs, {row.doc_id for row in self._sources}
        )

    def question_limits(self) -> QuestionLimiter:
        web = self._settings.web
        return QuestionLimiter(web.questions_per_minute_per_visitor, web.questions_per_day)

    def meta(self) -> Meta:
        finished = self._catalog.last_refreshed() if self._catalog_path.exists() else None
        return Meta(
            # Before the first ingest, "refreshed" is when the program facts were verified.
            last_refreshed=finished.astimezone().date() if finished else self._data.verified_on,
            income_bands=self._finder.income_bands,
            sample_questions=self._finder.sample_questions,
        )

    @property
    def _catalog_path(self) -> Path:
        return self._root / self._settings.paths.index_dir / "catalog.sqlite"

    @cached_property
    def _catalog(self) -> Catalog:
        return Catalog(self._catalog_path)

    @cached_property
    def _store(self) -> VectorStore:
        return ChromaStore(self._root / self._settings.paths.index_dir / "chroma")

    @cached_property
    def _embedder(self) -> Embedder:
        models = self._settings.models
        return self._embedder_override or SentenceTransformerEmbedder(
            models.embedding, models.query_instruction
        )

    @cached_property
    def _reranker(self) -> Reranker | None:
        if not self._settings.retrieval.rerank:
            return None
        return CrossEncoderReranker(self._settings.models.reranker)

    @cached_property
    def _answerer(self) -> Answerer:
        settings = self._settings
        llm = self._llm or build_llm(settings)
        prompt = self._root / settings.paths.prompt
        return Answerer(llm, load_prompt(prompt), prompt.stem, settings.retrieval.fallback_url)

    def ingest(
        self, doc_id: str | None = None, force: bool = False, dry_run: bool = False
    ) -> IngestRun:
        rows = [row for row in self._sources if row.phase == "v1"]
        if doc_id:
            rows = [row for row in rows if row.doc_id == doc_id]
            if not rows:
                raise UnknownDocumentError(doc_id)
        settings = self._settings
        options = settings.ingest
        fetcher = HttpFetcher(
            options.user_agent,
            options.timeout_seconds,
            options.attempts,
            options.seconds_between_requests,
        )
        pipeline = Pipeline(
            self._catalog,
            self._store,
            self._embedder,
            fetcher,
            raw_dir=self._root / settings.paths.raw_dir,
            root=self._root,
            chunk_size=settings.chunking.size_tokens,
            overlap=settings.chunking.overlap_tokens,
            config_hash=settings.config_hash(),
            strategy=settings.chunking.strategy,
        )
        return pipeline.run(rows, force=force, dry_run=dry_run, full=doc_id is None)

    def retrieve(self, question: str, utility: Utility = "PGE") -> list[RetrievedChunk]:
        if not (self._catalog_path.exists() and self._catalog.last_finished()):
            raise IndexNotBuiltError("run `rebate-rag ingest` first")
        return self._retriever.retrieve(question, utility)

    @property
    def _retriever(self) -> Retriever:
        options = self._settings.retrieval
        return Retriever(
            self._embedder,
            self._store,
            self._catalog,
            options.top_k,
            options.mode,
            options.candidates,
            options.rrf_k,
            self._reranker,
        )

    def indexed_texts(self) -> dict[str, list[str]]:
        """Every current chunk's text by document, to check that gold evidence exists."""
        return self._catalog.texts() if self._catalog_path.exists() else {}

    def ask(self, request: AskRequest) -> Answer:
        if asks_about_own_eligibility(request.question):
            return Answer(answerable=True, answer=USE_THE_FORM, use_form=True)
        chunks = self._retriever.with_status_evidence(
            self.retrieve(request.question, request.utility)
        )
        return self._answerer.answer(request.question, chunks)

    def utility_for_zip(self, zip_code: str) -> Utility | None:
        """A guess to pre-fill the form, or None when the ZIP code gives no hint."""
        if zip_code in self._finder.other_utility_zips:
            return "OTHER"
        if zip_code.startswith(tuple(self._finder.pge_zip_prefixes)):
            return "PGE"
        return None

    def find_programs(self, request: ProgramsRequest) -> ProgramsResponse:
        bands = {band.id: band for band in self._finder.income_bands}
        if request.income_band not in bands:
            raise UnknownIncomeBandError(request.income_band)
        band = bands[request.income_band]
        household = Household(
            zip=request.zip,
            utility=request.utility,
            household_size=request.household_size,
            income_min=band.min,
            income_max=band.max,
        )
        matches = eligible_programs(household, self._data.programs, self._today())
        return ProgramsResponse(
            in_territory=request.utility == "PGE",
            programs=[self._card(match) for match in matches],
        )

    def _card(self, match: ProgramMatch) -> ProgramCard:
        program = match.program
        available = match.status in ("open", "waitlist")
        url = program.apply_url if available else program.notice_url
        label = program.apply_label if available else "Read the notice"
        assert url and label  # guaranteed by Program's validator
        return ProgramCard(
            program_id=program.program_id,
            name=program.name,
            summary=program.summary,
            status=match.status,
            date_text=_date_text(match),
            verdict=match.verdict,
            reasons=[rule.text for rule in match.rules],
            link=Link(label=label, url=url),
        )


def _long(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _date_text(match: ProgramMatch) -> str:
    program = match.program
    if match.status in ("fully_reserved", "closed"):
        word = "Fully reserved" if match.status == "fully_reserved" else "Closed"
        since = program.status_as_of
        # A program the file lists as open was closed by its deadline passing.
        if program.status in ("open", "waitlist") and program.deadline:
            since = program.deadline
        return f"{word} since {_long(since)}"
    if program.deadline:
        return f"Apply by {_long(program.deadline)}"
    if program.income_rule and program.income_rule.valid_through:
        return f"Limits valid through {_long(program.income_rule.valid_through)}"
    return f"Checked {_long(program.status_as_of)}"


def build_service(root: Path, config: str = "config/default.yaml") -> Service:
    settings = load_settings(root / config)
    configure_logging(root / settings.paths.log_file)
    return Service(settings, root)
