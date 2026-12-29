# Rebate RAG

Energy efficiency program finder for Bay Area homeowners in PG&E territory. Eligibility comes
from tested rules over curated program data; explanations come from retrieval-augmented
generation over official documents, with citations and "as of" dates.

This is not an official PG&E tool.

![Finding programs, then asking whether HEEHRA rebates are still available](docs/images/demo.gif)

**Live demo:** https://rebate-rag-umc4wzqgua-uw.a.run.app (the first visit after a quiet spell is slow)

## What it does

- **Find programs:** enter a ZIP code, household size and income. Rules in code decide which of the
  programs in [programs.json](data/programs/programs.json) you can get, and why.
- **Ask a question:** answers come from the official documents listed in
  [sources.yaml](data/sources.yaml), with citations, "as of" dates and a warning when a cited
  program is reserved or closed.

Program facts were checked against official pages on December 29, 2026. They go out of date.

![A cited answer with a status warning](docs/images/answer.jpg)

## Quickstart

Needs [uv](https://docs.astral.sh/uv/) and [Ollama](https://ollama.com). Answers come from a free
model on your own machine. Get it once with `brew install ollama`, then, while `ollama serve` runs
in another terminal, `ollama pull gpt-oss:20b` (about 14 GB). Keep the server running.

```bash
uv sync --locked
uv run rebate-rag ingest                   # downloads the sources and a small embedding model
uv run uvicorn app.main:app --port 8765    # then open http://localhost:8765
```

On a fresh clone with packages and models already downloaded, the first cited answer took about
100 seconds. First-time downloads are extra and depend on your connection.

Other commands:

```bash
uv run rebate-rag ask "Who can use Energy Savings Assistance?"
uv run rebate-rag eval --note "what changed"   # scores retrieval; needs no API key
uv run pytest
```

For a hosted deployment with answers from Groq, see [deploying to Cloud Run](docs/DEPLOY.md).

To use Claude instead, set `llm_provider: claude` in [config/default.yaml](config/default.yaml)
and sign in with `ant auth login`, or set `ANTHROPIC_API_KEY` in `.env`
(ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

## Architecture

```mermaid
flowchart LR
    manifest[sources.yaml] --> ingest[Fetch, parse, chunk, embed]
    ingest --> catalog[(SQLite: versions, keyword index)]
    ingest --> vectors[(Chroma: vectors)]
    page[Web page and CLI] --> service[Service]
    service --> rules[Eligibility rules]
    rules --> programs[(programs.json)]
    service --> retriever[Keyword and vector search]
    retriever --> catalog
    retriever --> vectors
    retriever --> answerer[Local model writes the answer]
    answerer --> check[Citation and status checks]
    evals[Eval command] --> service
```

## Results

Retrieval only: did a passage holding the answer come back? ([all runs](docs/experiments.md))

| Question set | Hit rate at 1 | Hit rate at 5 | MRR |
| --- | --- | --- | --- |
| 9 held-out test questions, run once | 67% | **78%** | 0.70 |
| 32 development questions | 72% | 91% | 0.80 |

- The held-out number is the fairer one, and it is below the 85% target. It was run before the
  status-evidence fix, which changes what the model sees but not search ranking.
- The development questions were written from the indexed text, so they favor keyword search.
- With nine questions, one hit is worth 11 points.

What was tried on the first 27 development questions, by hit rate at 1: vector search 67%,
structure-aware chunking 78%, **keyword plus vector 85%**, both together 74%, adding a reranker 81%
([decision](docs/adr/0008-hybrid-retrieval.md)).

## Limits

- Answer quality is only spot-checked: five questions returned cited answers in 5 to 9 seconds.
  Faithfulness, correctness and refusals are not scored.
- A cited passage is checked to exist, not to support its sentence, except for reserved or closed
  claims ([decision](docs/adr/0009-status-claims-need-supporting-text.md)).
- Bay Area ZIP matching is approximate, and most "Open" statuses are inferred from an apply link.
- PyMuPDF, used to read PDFs, is AGPL licensed ([third-party licenses](THIRD_PARTY.md)).
- The demo runs on free tiers, so it takes only a few questions a minute ([how it is deployed](docs/DEPLOY.md)).

See [the spec](docs/SPEC.md), [the design](docs/DESIGN.md) and [the decision records](docs/adr/).

## License

[MIT](LICENSE). Some dependencies and assets have their own [licenses](THIRD_PARTY.md).

## Author

Alex Deane
