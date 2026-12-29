# Rebate RAG

Energy efficiency program finder for Bay Area homeowners in PG&E territory. Eligibility comes
from tested rules over curated program data; explanations come from retrieval-augmented
generation over official documents, with citations and "as of" dates.

This is not an official PG&E tool.

## Status

M0 (foundation). There is no program finder or question answering yet.

## Quickstart

```bash
uv sync --locked
uv run rebate-rag --help
uv run pytest
uv run pre-commit install
```

See [the spec](docs/SPEC.md), [the design](docs/DESIGN.md) and [the decision records](docs/adr/).

## Author

Alex Deane
