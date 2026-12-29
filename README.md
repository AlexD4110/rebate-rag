# Rebate RAG

Energy efficiency program finder for Bay Area homeowners in PG&E territory. Eligibility comes
from tested rules over curated program data; explanations come from retrieval-augmented
generation over official documents, with citations and "as of" dates.

This is not an official PG&E tool.

## Status

M5 complete (fresh ingestion). Rerunning `ingest` redoes nothing for unchanged pages, and a
document removed from the manifest leaves the index ([decision](docs/adr/0010-fresh-ingestion.md)). The page lists programs with their status and date, from
[data/programs/programs.json](data/programs/programs.json), checked against official pages on
December 29, 2026. Questions are answered from the documents in
[data/sources.yaml](data/sources.yaml) using fixed-size chunks and vector search, with citations.

**Retrieval** ([experiments](docs/experiments.md), [decision](docs/adr/0008-hybrid-retrieval.md)):

| Question set | Hit rate at 1 | Hit rate at 5 | MRR |
| --- | --- | --- | --- |
| 27 development questions | 85% | 96% | 0.91 |
| 9 held-out test questions, run once | 67% | 78% | 0.70 |

The test result is the fairer one, and it is below the 85% target. The development questions were
written from the indexed text.

A cited chunk is checked to exist, not to support its sentence, except for reserved or closed
claims ([decision](docs/adr/0009-status-claims-need-supporting-text.md)).

**Answers:** five smoke questions returned cited answers from the local model (`gpt-oss:20b`), in
5 to 9 seconds each. That is a spot check: faithfulness, correctness and refusals are not scored.

## Quickstart

```bash
uv sync --locked
uv run rebate-rag ingest   # downloads the sources and a small embedding model
uv run rebate-rag ask "Who can use Energy Savings Assistance?"
uv run rebate-rag eval --note "what changed"   # scores retrieval; needs no API key
uv run pytest
uv run uvicorn app.main:app --reload
uv run pre-commit install
```

Answers come from a free model on your own machine, through [Ollama](https://ollama.com). Before
asking questions, once: `brew install ollama`, then with the server running (`ollama serve`)
`ollama pull gpt-oss:20b` (about 14 GB). Keep `ollama serve` running while you use the app.

To use Claude instead, set `llm_provider: claude` in [config/default.yaml](config/default.yaml)
and sign in with `ant auth login`, or set `ANTHROPIC_API_KEY` in `.env`
(ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

See [the spec](docs/SPEC.md), [the design](docs/DESIGN.md) and [the decision records](docs/adr/).

## Author

Alex Deane
