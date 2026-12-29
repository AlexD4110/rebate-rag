# Rebate RAG

Energy efficiency program finder for Bay Area homeowners in PG&E territory. Eligibility comes
from tested rules over curated program data; explanations come from retrieval-augmented
generation over official documents, with citations and "as of" dates.

This is not an official PG&E tool.

## Status

M1 (program finder). The page lists programs with their status and date, from
[data/programs/programs.json](data/programs/programs.json), checked against official pages on
December 29, 2026. Question answering arrives in M2.

## Quickstart

```bash
uv sync --locked
uv run rebate-rag --help
uv run pytest
uv run uvicorn app.main:app --reload
uv run pre-commit install
```

See [the spec](docs/SPEC.md), [the design](docs/DESIGN.md) and [the decision records](docs/adr/).

## Author

Alex Deane
