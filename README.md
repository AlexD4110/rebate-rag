# Rebate RAG

Energy efficiency program finder for Bay Area homeowners in PG&E territory. Eligibility comes
from tested rules over curated program data; explanations come from retrieval-augmented
generation over official documents, with citations and "as of" dates.

This is not an official PG&E tool.

## Status

M2 (naive RAG). The page lists programs with their status and date, from
[data/programs/programs.json](data/programs/programs.json), checked against official pages on
December 29, 2026. Questions are answered from the documents in
[data/sources.yaml](data/sources.yaml) using fixed-size chunks and vector search, with citations.
Retrieval quality has not been measured yet; that is M3.

## Quickstart

```bash
uv sync --locked
uv run rebate-rag ingest   # downloads the sources and a small embedding model
uv run rebate-rag ask "Who can use Energy Savings Assistance?"
uv run pytest
uv run uvicorn app.main:app --reload
uv run pre-commit install
```

Answering needs Claude API credentials: `ant auth login`, or `ANTHROPIC_API_KEY` in `.env`
(ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

See [the spec](docs/SPEC.md), [the design](docs/DESIGN.md) and [the decision records](docs/adr/).

## Author

Alex Deane
