"""The source manifest, `data/sources.yaml`: what is in the corpus."""

from datetime import date
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import TypeAdapter, ValidationError, model_validator

from rebate_rag.models import Audience, HttpsUrl, Record, Slug, Status


class ManifestError(Exception):
    """The manifest cannot be read or holds a bad row."""


class SourceRow(Record):
    doc_id: Slug
    url: HttpsUrl | None = None
    local_path: str | None = None
    publisher: str
    title: str
    audience: Audience
    utility: list[Literal["PGE", "statewide"]]
    program_ids: list[Slug]
    # Background documents describe no single program, so they carry no status.
    program_status: Status | None = None
    status_as_of: date | None = None
    # A newer doc_id. Superseded documents are left out of retrieval by default.
    superseded_by: Slug | None = None
    phase: Literal["v1", "later"]

    @model_validator(mode="after")
    def _can_be_found(self) -> Self:
        if not (self.url or self.local_path):
            raise ValueError(f"{self.doc_id}: needs url or local_path")
        if self.program_status and not self.status_as_of:
            raise ValueError(f"{self.doc_id}: a status needs status_as_of")
        return self


def load_manifest(path: Path) -> list[SourceRow]:
    try:
        rows = TypeAdapter(list[SourceRow]).validate_python(
            yaml.safe_load(path.read_text(encoding="utf-8"))
        )
    except (OSError, yaml.YAMLError, ValidationError) as error:
        raise ManifestError(f"cannot load {path}: {error}") from error
    ids = [row.doc_id for row in rows]
    if len(ids) != len(set(ids)):
        raise ManifestError(f"duplicate doc_id in {path}")
    if missing := {row.superseded_by for row in rows if row.superseded_by} - set(ids):
        raise ManifestError(f"superseded_by names unknown documents: {sorted(missing)}")
    return rows
