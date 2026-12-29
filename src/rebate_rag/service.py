"""The one entry point for the web page, the CLI and the eval harness."""

from collections.abc import Callable
from datetime import date
from pathlib import Path

from pydantic import Field

from rebate_rag.config import IncomeBand, Settings, load_settings
from rebate_rag.ingest.manifest import load_manifest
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


class UnknownIncomeBandError(Exception):
    """The request names an income band that is not configured."""


class Service:
    def __init__(self, settings: Settings, root: Path, today: Callable[[], date] = date.today):
        self._finder = settings.finder
        self._today = today
        sources = load_manifest(root / settings.paths.sources)
        self._data = load_programs(root / settings.paths.programs, {row.doc_id for row in sources})

    def meta(self) -> Meta:
        # Until ingest runs exist (M5), "refreshed" is when the program facts were verified.
        return Meta(
            last_refreshed=self._data.verified_on,
            income_bands=self._finder.income_bands,
            sample_questions=self._finder.sample_questions,
        )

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
    return Service(load_settings(root / config), root)
