from datetime import date
from pathlib import Path

import pytest

from rebate_rag.config import load_settings
from rebate_rag.programs.loader import ProgramDataError, json_schema, load_programs
from rebate_rag.service import ProgramCard, ProgramsRequest, Service, UnknownIncomeBandError

ROOT = Path(__file__).parents[2]


def service(today: date = date(2026, 12, 29)) -> Service:
    return Service(load_settings(ROOT / "config" / "default.yaml"), ROOT, today=lambda: today)


def cards(
    band: str = "40k-60k", size: int = 3, today: date = date(2026, 12, 29)
) -> dict[str, ProgramCard]:
    request = ProgramsRequest(zip="94110", utility="PGE", household_size=size, income_band=band)
    return {card.program_id: card for card in service(today).find_programs(request).programs}


def test_curated_data_loads_and_has_enough_programs() -> None:
    assert 8 <= len(cards("up-to-40k")) <= 12


def test_esa_card_matches_the_published_limit() -> None:
    card = cards()["pge-esa"]
    assert card.verdict == "qualifies"
    assert "The income limit for 3 people is $68,300 a year." in card.reasons
    assert card.date_text == "Limits valid through May 31, 2027"


def test_reserved_program_links_to_its_notice() -> None:
    card = cards()["heehra-single-family"]
    assert card.date_text == "Fully reserved since February 24, 2026"
    assert card.link.label == "Read the notice"


def test_passed_deadline_shows_as_closed() -> None:
    card = cards(today=date(2027, 3, 11))["baaqmd-clean-heet"]
    assert (card.status, card.date_text) == ("closed", "Closed since March 10, 2027")
    assert card.link.label == "Read the notice"


@pytest.mark.parametrize(
    ("zip_code", "utility"), [("94110", "PGE"), ("94301", "OTHER"), ("90001", None)]
)
def test_utility_guess(zip_code: str, utility: str | None) -> None:
    assert service().utility_for_zip(zip_code) == utility


def test_unknown_income_band() -> None:
    with pytest.raises(UnknownIncomeBandError):
        cards(band="nope")


def test_committed_schema_is_current() -> None:
    assert (ROOT / "data/programs/programs.schema.json").read_text() == json_schema()


def test_program_citing_an_unknown_document_is_rejected() -> None:
    with pytest.raises(ProgramDataError, match="unknown sources"):
        load_programs(ROOT / "data/programs/programs.json", known_doc_ids=set())
