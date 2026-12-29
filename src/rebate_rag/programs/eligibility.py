"""Deterministic eligibility rules. Pure functions: no files, no clock, no model."""

from collections.abc import Iterable
from datetime import date

from rebate_rag.models import (
    Household,
    IncomeRule,
    Program,
    ProgramMatch,
    RuleResult,
    Status,
    Verdict,
)

_STATUS_ORDER: dict[Status, int] = {"open": 0, "waitlist": 1, "fully_reserved": 2, "closed": 3}
_VERDICT_ORDER: dict[Verdict, int] = {"qualifies": 0, "may_qualify": 1, "over_limit": 2}


def eligible_programs(
    household: Household, programs: Iterable[Program], today: date
) -> list[ProgramMatch]:
    """Programs that serve this home, open ones first, each explaining its verdict."""
    matches = [
        match
        for program in programs
        if _serves(program, household)
        and (match := _evaluate(program, household, today)) is not None
    ]
    return sorted(matches, key=lambda m: (_STATUS_ORDER[m.status], _VERDICT_ORDER[m.verdict]))


def _serves(program: Program, household: Household) -> bool:
    if household.utility not in program.utilities:
        return False
    if program.territory == "all":
        return True
    return household.zip.startswith(tuple(program.territory))


def _evaluate(program: Program, household: Household, today: date) -> ProgramMatch | None:
    source = program.source_doc_ids[0]
    rules: list[RuleResult] = []
    verdict: Verdict = "qualifies"
    if program.income_rule:
        checked = _check_income(program.income_rule, household)
        if checked is None:
            return None
        verdict, rule = checked
        rules.append(rule)
    elif program.income_note:
        verdict = "may_qualify"
        rules.append(
            RuleResult(
                rule="income", outcome="unknown", text=program.income_note, source_doc_id=source
            )
        )
    else:
        rules.append(
            RuleResult(
                rule="income",
                outcome="passed",
                text="This program has no income limit.",
                source_doc_id=source,
            )
        )
    if program.location_note:
        verdict = "may_qualify" if verdict == "qualifies" else verdict
        rules.append(
            RuleResult(
                rule="location",
                outcome="unknown",
                text=program.location_note,
                source_doc_id=source,
            )
        )
    rules += [
        RuleResult(rule="requirement", outcome="unknown", text=text, source_doc_id=source)
        for text in program.requirements
    ]
    expired = program.deadline is not None and today > program.deadline
    status: Status = "closed" if expired else program.status
    return ProgramMatch(program=program, status=status, verdict=verdict, rules=rules)


def _check_income(rule: IncomeRule, household: Household) -> tuple[Verdict, RuleResult] | None:
    """Compare an income band with the limit; None means the income is under the floor."""
    size, low, high = household.household_size, household.income_min, household.income_max
    limits = [table.limits[size] for table in rule.tables]
    lowest, highest = min(limits), max(limits)
    floor = rule.floor.limits[size] if rule.floor else None
    if floor is not None and high is not None and high <= floor:
        return None

    verdict: Verdict
    if low > highest:
        verdict = "over_limit"
    elif high is not None and high <= lowest and (floor is None or low > floor):
        verdict = "qualifies"
    else:
        verdict = "may_qualify"

    people = "1 person" if size == 1 else f"{size} people"
    if floor is not None:
        text = f"For {people}, income must be over ${floor:,} and at most ${highest:,} a year."
    elif lowest == highest:
        text = f"The income limit for {people} is ${highest:,} a year."
    else:
        text = (
            f"The income limit for {people} is ${lowest:,} to ${highest:,} a year, "
            "depending on your county."
        )
    outcome = {"qualifies": "passed", "over_limit": "failed", "may_qualify": "unknown"}[verdict]
    return verdict, RuleResult.model_validate(
        {"rule": "income", "outcome": outcome, "text": text, "source_doc_id": rule.source_doc_id}
    )
