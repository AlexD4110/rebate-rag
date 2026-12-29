from datetime import date
from typing import Any

import pytest
from pydantic import ValidationError

from rebate_rag.programs.eligibility import eligible_programs
from tests.unit.factories import household, income, program, table

TODAY = date(2026, 6, 1)
LIMIT = 50_000  # limit for a household of one in `table(LIMIT)`


@pytest.mark.parametrize(
    ("low", "high", "size", "verdict"),
    [
        (0, LIMIT, 1, "qualifies"),  # band ends exactly at the limit
        (0, LIMIT - 1, 1, "qualifies"),
        (0, LIMIT + 1, 1, "may_qualify"),  # one dollar over the top of the band
        (LIMIT, LIMIT + 5, 1, "may_qualify"),  # limit is the bottom of the band
        (LIMIT + 1, LIMIT + 5, 1, "over_limit"),  # one dollar over
        (LIMIT + 1, None, 1, "over_limit"),
        (1, None, 1, "may_qualify"),
        (LIMIT + 1, LIMIT + 10_000, 2, "qualifies"),  # bigger household, higher limit
    ],
)
def test_income_boundaries(low: int, high: int | None, size: int, verdict: str) -> None:
    rules = [program(income_rule=income(table(LIMIT)))]
    [match] = eligible_programs(household(low, high, size), rules, TODAY)
    assert match.verdict == verdict


@pytest.mark.parametrize(
    ("low", "high", "verdict"),
    [
        (0, 40_000, "qualifies"),  # under every county's limit
        (40_001, 50_000, "may_qualify"),  # depends on the county
        (60_001, 70_000, "over_limit"),  # over every county's limit
    ],
)
def test_limits_that_vary_by_area(low: int, high: int, verdict: str) -> None:
    rule = income(table(40_000, area="North"), table(60_000, area="South"))
    [match] = eligible_programs(household(low, high), [program(income_rule=rule)], TODAY)
    assert match.verdict == verdict
    assert "$40,000 to $60,000" in match.rules[0].text


@pytest.mark.parametrize(
    ("low", "high", "verdicts"),
    [
        (0, 30_000, []),  # entirely under the floor: a different program covers this
        (20_000, 40_000, ["may_qualify"]),  # straddles the floor
        (30_001, 40_000, ["qualifies"]),
    ],
)
def test_income_floor(low: int, high: int, verdicts: list[str]) -> None:
    rule = income(table(LIMIT), floor=table(30_000))
    matches = eligible_programs(household(low, high), [program(income_rule=rule)], TODAY)
    assert [m.verdict for m in matches] == verdicts


@pytest.mark.parametrize(
    ("changes", "verdict", "outcome"),
    [
        ({}, "qualifies", "passed"),
        ({"income_note": "Based on area income."}, "may_qualify", "unknown"),
        ({"location_note": "Only in some cities."}, "may_qualify", "unknown"),
    ],
)
def test_without_an_income_table(changes: dict[str, Any], verdict: str, outcome: str) -> None:
    [match] = eligible_programs(household(0, 1), [program(**changes)], TODAY)
    assert match.verdict == verdict
    assert outcome in [rule.outcome for rule in match.rules]


@pytest.mark.parametrize(
    ("territory", "zip_code", "shown"),
    [
        ("all", "93701", True),
        (["941"], "94110", True),
        (["95620"], "95620", True),
        (["941"], "93701", False),
    ],
)
def test_territory(territory: Any, zip_code: str, shown: bool) -> None:
    home = household(0, 1, zip=zip_code)
    assert bool(eligible_programs(home, [program(territory=territory)], TODAY)) is shown


def test_other_utility_gets_nothing() -> None:
    assert eligible_programs(household(0, 1, utility="OTHER"), [program()], TODAY) == []


@pytest.mark.parametrize("status", ["fully_reserved", "closed"])
def test_unavailable_programs_are_still_shown(status: str) -> None:
    [match] = eligible_programs(household(0, 1), [program(status=status)], TODAY)
    assert match.status == status


@pytest.mark.parametrize(
    ("today", "status"), [(date(2026, 6, 1), "open"), (date(2026, 6, 2), "closed")]
)
def test_deadline_closes_a_program(today: date, status: str) -> None:
    rules = [program(deadline="2026-06-01")]
    [match] = eligible_programs(household(0, 1), rules, today)
    assert match.status == status


def test_open_programs_come_first() -> None:
    rules = [program(program_id="a", status="closed"), program(program_id="b")]
    matches = eligible_programs(household(0, 1), rules, TODAY)
    assert [m.program.program_id for m in matches] == ["b", "a"]


@pytest.mark.parametrize(
    "changes",
    [
        {"apply_url": None},
        {"apply_url": "http://example.org"},
        {"status": "closed", "notice_url": None},
        {"source_doc_ids": []},
        {"income_rule": income({"area": None, "limits": {1: 1}})},
    ],
)
def test_bad_records_fail_loudly(changes: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        program(**changes)
