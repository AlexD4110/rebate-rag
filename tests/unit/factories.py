"""Small made-up records, so rule tests never depend on real program facts."""

from typing import Any

from rebate_rag.models import Household, Program


def table(base: int, step: int = 10_000, area: str | None = None) -> dict[str, Any]:
    return {"area": area, "limits": {size: base + step * (size - 1) for size in range(1, 9)}}


def program(**changes: Any) -> Program:
    data: dict[str, Any] = {
        "program_id": "sample",
        "name": "Sample program",
        "administrator": "Someone",
        "summary": "Gives something.",
        "utilities": ["PGE"],
        "territory": "all",
        "audience": "homeowner",
        "incentive_type": "rebate",
        "status": "open",
        "status_as_of": "2026-01-01",
        "source_doc_ids": ["doc"],
        "apply_label": "Apply",
        "apply_url": "https://example.org/apply",
        "notice_url": "https://example.org/notice",
    }
    return Program.model_validate(data | changes)


def income(*tables: dict[str, Any], **changes: Any) -> dict[str, Any]:
    return {"tables": list(tables), "source_doc_id": "doc"} | changes


def household(low: int, high: int | None, size: int = 1, **changes: Any) -> Household:
    data: dict[str, Any] = {
        "zip": "94110",
        "utility": "PGE",
        "household_size": size,
        "income_min": low,
        "income_max": high,
    }
    return Household.model_validate(data | changes)
