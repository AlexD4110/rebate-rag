"""Load and validate the curated program file."""

import json
from pathlib import Path

from pydantic import ValidationError

from rebate_rag.models import ProgramFile


class ProgramDataError(Exception):
    """The program file cannot be read or holds a bad record."""


def load_programs(path: Path, known_doc_ids: set[str]) -> ProgramFile:
    """Load programs and check every cited document exists in the manifest."""
    try:
        data = ProgramFile.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as error:
        raise ProgramDataError(f"cannot load {path}: {error}") from error
    for program in data.programs:
        cited = set(program.source_doc_ids)
        if program.income_rule:
            cited.add(program.income_rule.source_doc_id)
        if missing := cited - known_doc_ids:
            raise ProgramDataError(f"{program.program_id}: unknown sources {sorted(missing)}")
    return data


def json_schema() -> str:
    return json.dumps(ProgramFile.model_json_schema(), indent=2) + "\n"
