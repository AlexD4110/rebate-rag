# Rebate RAG: Technical Spec

Oct 27, 2026 · @Alex

## Overview

Rebate RAG answers two questions for Bay Area homeowners in PG&E (Pacific Gas and Electric) territory: "Which energy efficiency programs can I use?" and "How does this program work?" Eligibility comes from deterministic rules over curated program data. Explanations come from RAG (retrieval-augmented generation) over official program documents, and every answer cites its source and states an "as of" date.

**Problem.** Program rules are spread across dozens of PDFs and web pages that change often. Many pages still describe rebates that are already fully reserved, so homeowners act on stale information.

**Users**

| User | In V1 | Main question |
| --- | --- | --- |
| Homeowner | Yes | What can I get, and what do I need to apply? |
| New construction business | Later | What design help and incentives apply to my building? |
| Account manager | Later | Which programs and measures fit customers in this area? |

**Goals**

1. Correct eligibility: decided by tested Python rules, never by an LLM (large language jmodel).
2. Grounded answers: every claim cites a retrieved chunk, with the source's status and date.
3. Measured quality: a versioned evaluation set, and a logged score for every change.
4. Production habits: incremental ingestion, automated tests, CI (continuous integration), reproducible configuration.

**Non-goals for V1:** user accounts, payments, applying for programs on the user's behalf, and territories outside PG&E. The project uses public documents only, so it can be open-sourced and demoed freely.

**Success metrics** (proposed targets; confirm them after the baseline run in M3)

| Metric | What it measures | V1 target |
| --- | --- | --- |
| Hit rate at 5 | The chunk holding the answer appears in the top 5 results | 85% or higher on the test set |
| Faithfulness | Share of answer claims supported by the retrieved text | 90% or higher |
| Stale-status accuracy | "Can I still get X?" answered with the correct status and date | All stale-status questions |
| Refusal accuracy | Says it does not know when the corpus lacks the answer | 90% or higher |
| Latency | Time from question to answer, p95 (95th percentile) | Under 8 seconds |

## Scope and phases

V1 is a single local web page for homeowners, built on the 20 V1 sources from RAG_Starter_Sources.xlsx and a hand-curated program file. Each later phase adds one capability without rewriting what V1 built.

**In V1**

- Inputs: ZIP code, utility confirmation, household size and household income band
- An eligible-programs list computed from `data/programs/programs.json`
- A question box answered by RAG over the V1 documents, filtered to the user's utility
- Citations on every answer: document title, link, page or section, and "as of" date
- Incremental ingestion driven by a source manifest (`data/sources.yaml`)
- An evaluation harness with a development set and a sealed test set

**Not in V1:** automated crawling (V1 fetches only the URLs in the manifest, or reads files you downloaded by hand), the Rewiring America API (application programming interface), DSIRE (Database of State Incentives for Renewables and Efficiency), and hosting.

| Phase | Adds | Why it matters |
| --- | --- | --- |
| V1 Homeowner finder | Everything listed above | A working, measured portfolio demo |
| V2 Freshness | Scheduled re-fetch of manifest URLs, change alerts, status badges driven by the latest fetch | "As of" dates stay current without manual work |
| V3 Structured feeds | Rewiring America API loaded into the program table; an LLM classifier that routes free-text questions | Coverage beyond hand curation |
| V4 More users | New construction corpus (CEDA, California Energy Design Assistance) and account manager corpus (eTRM, electronic Technical Reference Manual; CPUC, California Public Utilities Commission filings), plus an audience filter | All three user types |
| V5 Deploy (optional) | Docker container, hosted vector store (pgvector or Databricks Vector Search) | A public demo link |

## Architecture

The system has two paths that share three data stores: an offline ingestion path that builds the index, and an online question path that reads it.

```mermaid
flowchart LR
    subgraph offline["Offline: rebate-rag ingest"]
        manifest["Manifest<br/>sources.yaml, one row per doc"] --> fetch["Fetch<br/>save raw file, skip unchanged"]
        fetch --> parse["Parse<br/>PDF or HTML to Markdown, pages"]
        parse --> chunk["Chunk<br/>split by heading, tables intact"]
        chunk --> embed["Embed<br/>one vector per chunk"]
    end
    raw[("Raw files<br/>data/raw, not committed")]
    catalog[("Catalog, SQLite<br/>documents, versions, hashes, keyword index")]
    vectors[("Vector store, Chroma<br/>vectors, filters")]
    programs[("Program data<br/>programs.json, edited by hand")]
    fetch --> raw
    chunk --> catalog
    embed --> vectors
    subgraph online["Online: a homeowner asks"]
        ui["Web page<br/>ZIP, utility, income, question"] --> service["Service<br/>one entry point for UI and eval"]
        evals["Eval harness<br/>dev and test sets"] --> service
        service --> router["Router<br/>inputs to rules, questions to RAG"]
        router --> eligibility["Eligibility<br/>Python rules, no LLM"]
        router --> retriever["Retriever<br/>hybrid search, then rerank"]
        retriever --> answerer["Answerer<br/>Claude answers, checks citations"]
    end
    eligibility --> programs
    retriever -->|reads| catalog
    retriever -->|reads| vectors
```

At question time the router sends form inputs to the eligibility rules and free-text questions to the retriever. Both results return to the UI through the service layer, which is also the only thing the eval harness calls, so evaluation measures exactly what users see.

## Tech stack

Everything runs locally on your Mac with one install command, and every external service sits behind an interface so it can be swapped. Pick boring, well-maintained tools for plumbing and spend the novelty on retrieval.

| Layer | Choice | Why | Swap path |
| --- | --- | --- | --- |
| Language | Python 3.12 | Best RAG library support; matches your work stack | None needed |
| Packages and environments | uv, with `uv.lock` committed | One fast tool for installs, virtual environments and a lockfile, so builds are reproducible | Poetry |
| Data models and config | Pydantic v2, pydantic-settings | Validates program records, manifest rows and settings at load time, so bad data fails loudly | None needed |
| CLI (command-line interface) | Typer | `rebate-rag ingest`, `ask`, `eval` as typed commands | Click |
| Catalog and keyword search | SQLite with FTS5 (Full-Text Search version 5) | One file, no server; FTS5 gives BM25 (Best Matching 25) keyword ranking for free | PostgreSQL |
| Vector store | Chroma, persistent local mode | Simple, supports metadata filters | pgvector or Databricks Vector Search (V5) |
| PDF parsing | PyMuPDF via pymupdf4llm | Outputs Markdown that keeps headings, page numbers and simple tables | Docling for complex tables |
| HTML parsing | trafilatura | Strips navigation and footers, keeps the main text | BeautifulSoup |
| HTTP (Hypertext Transfer Protocol) | httpx with tenacity retries | Timeouts, retries and conditional requests (ETag headers) | requests |
| Embeddings | sentence-transformers with a small open model, for example a BGE (BAAI General Embedding) small model | Free, offline, deterministic; nothing to pay while iterating | A hosted embedding API, set in config |
| Reranker | A cross-encoder model through sentence-transformers | Re-sorts 30 candidates down to the best 5 | A hosted rerank API |
| LLM | Claude through the Anthropic Python SDK (software development kit), model ID in config | Strong at following "cite only the context" rules; structured output | Any provider behind the same interface |
| UI (user interface) | One HTML, CSS and JavaScript page served by FastAPI | Full control of the split-panel layout and motion, with no build step | React if the page grows |
| Quality | ruff (lint and format), mypy (strict type checks), pytest with pytest-cov, pre-commit | Catches errors before commit and in CI | None needed |
| CI | GitHub Actions | Free for public repos; runs on every pull request | None needed |

Before adding any package, confirm the exact name on PyPI (the Python Package Index), its publisher and its recent release history. Typo-named lookalike packages are a real supply-chain risk.

## Repository layout

Use the `src` layout with one package, `rebate_rag`, split into modules by responsibility. Code that talks to the outside world (files, HTTP, Chroma, Claude) lives in adapters behind small interfaces, so tests can swap in fakes.

```text
Rebate_Rag/
├── pyproject.toml            # dependencies, tool config (ruff, mypy, pytest)
├── uv.lock
├── README.md                 # quickstart, architecture, results table
├── CLAUDE.md                 # instructions Claude Code reads every session
├── .env.example              # ANTHROPIC_API_KEY=, no real values
├── .pre-commit-config.yaml
├── .github/workflows/ci.yml
├── config/
│   ├── default.yaml          # chunk size, top_k, model IDs, paths
│   └── experiments/          # baseline.yaml, hybrid.yaml, rerank.yaml ...
├── data/
│   ├── sources.yaml          # source manifest (committed)
│   ├── programs/programs.json# curated program records (committed)
│   ├── raw/                  # fetched files (gitignored)
│   └── index/                # SQLite catalog + Chroma (gitignored)
├── eval/
│   ├── questions.dev.jsonl   # about 30 labeled questions
│   ├── questions.test.jsonl  # about 10, sealed until M4
│   └── runs/                 # per-run results (gitignored)
├── prompts/
│   └── answer_v1.md          # versioned prompt templates
├── docs/
│   ├── SPEC.md               # this spec, exported
│   ├── experiments.md        # one row per eval run
│   └── adr/                  # architecture decision records
├── src/rebate_rag/
│   ├── config.py             # Settings: YAML + environment variables
│   ├── models.py             # Program, SourceDocument, Chunk, Citation ...
│   ├── programs/             # loader.py, eligibility.py
│   ├── ingest/               # manifest.py, fetch.py, parse.py, chunk.py, pipeline.py
│   ├── index/                # catalog.py (SQLite), vectors.py, keyword.py, embedder.py
│   ├── retrieve/             # retriever.py, fusion.py, rerank.py, filters.py
│   ├── generate/             # prompts.py, answerer.py, citations.py, llm.py
│   ├── evaluation/           # dataset.py, metrics.py, judge.py, runner.py
│   ├── router.py
│   ├── service.py            # the one entry point for UI, CLI and eval
│   └── cli.py
├── app/
│   ├── main.py               # FastAPI routes; calls service.py only
│   └── static/               # index.html, styles.css, app.js
└── tests/
    ├── unit/
    ├── integration/
    └── fixtures/             # tiny sample PDF, HTML page, programs.json
```

**Dependency rules**

- The UI, CLI and eval runner call `service.py` and nothing else. That keeps behavior identical in all three.
- `programs/`, `retrieve/`, `generate/` and `ingest/` never import from `app/` or `cli.py`.
- Each adapter has a `typing.Protocol` interface (`VectorStore`, `Embedder`, `LLMClient`, `Fetcher`). Production code depends on the protocol; tests pass a fake.
- Do not commit third-party PDFs. They bloat the repo and their licenses vary. Commit the manifest and content hashes, and let `rebate-rag ingest` fetch the files.

## Data model

Four record types carry the system: Program (structured, for eligibility), SourceDocument and Chunk (for RAG), and IngestRun (for auditing the pipeline). Each is a Pydantic model in `models.py`; the full 32-field metadata template in RAG_Starter_Sources.xlsx stays the reference, and the fields below are the ones code depends on.

**Program** (one per record in `programs.json`)

| Field | Type | Example |
| --- | --- | --- |
| program_id | slug | `pge-esa` |
| name, administrator | text | Energy Savings Assistance, PG&E |
| utilities | list of codes | `["PGE"]` |
| territory | ZIP list or `"all"` | `all` |
| audience | enum | `homeowner` |
| incentive_type | enum | `free_install`, `rebate`, `financing` |
| income_rule | object or null | max household income per household size, with source |
| status | enum | `open`, `waitlist`, `fully_reserved`, `closed` |
| status_as_of | date | 2026-02-24 |
| source_doc_ids | list | links to the documents that prove each fact |
| apply_url | URL | the official application page |

**SourceDocument** (one per manifest row and version, stored in the SQLite catalog)

| Field | Purpose |
| --- | --- |
| doc_id | Stable slug from the manifest, for example `techclean-heehra-rebates` |
| version | Increments when the content changes |
| url, publisher, title | Where it came from; shown in citations |
| audience, utility, program_ids | Metadata filters |
| program_status, status_as_of | Drives "as of" answers |
| fetched_at, content_hash | SHA-256 (Secure Hash Algorithm, 256-bit) of the raw bytes; detects changes |
| superseded_by | Newer doc_id or version; superseded documents are excluded by default |
| is_current | True only for the latest version |

**Chunk** (one per piece of a document version)

| Field | Purpose |
| --- | --- |
| chunk_id | `{doc_id}@{hash8}#{ordinal}`, so a new version never collides with an old one |
| doc_id, version | Parent document |
| text | The chunk itself, also indexed in FTS5 |
| heading_path | For example `Eligibility > Income limits`; prepended to the text before embedding |
| page_start, page_end | Page citation |
| token_count | For tuning chunk size |
| embedding_model | Model name and version; mixing models in one index is refused |
| inherited metadata | utility, audience, program_status, status_as_of, copied from the document so filters run at chunk level |

**IngestRun:** run_id, started_at, finished_at, config hash, counts (fetched, unchanged, changed, failed, chunks added, chunks removed) and error messages. It answers "what changed last night?" without reading logs.

## Ingestion pipeline

`rebate-rag ingest` turns the manifest into searchable chunks, and a rerun with no source changes does no embedding work. The manifest is the single source of truth for what is in the corpus.

**Manifest row** (`data/sources.yaml`)

```yaml
- doc_id: techclean-heehra-rebates
  url: https://techcleanca.com/...        # official page only
  local_path: null                        # or data/raw/manual/<file>.pdf for hand downloads
  publisher: TECH Clean California
  audience: homeowner
  utility: [statewide]
  program_ids: [heehra]
  program_status: fully_reserved
  status_as_of: 2026-02-24
  phase: v1
```

**Stages** (each a pure function plus one adapter, so each can be tested alone)

1. **Load manifest.** Validate every row with Pydantic. Duplicate doc_ids or a missing url and local_path fail the run before any work.
2. **Fetch.** Download with httpx (10-second timeout, 3 retries with backoff, a descriptive User-Agent, one request per second per host). Send the stored ETag or Last-Modified header so unchanged pages return 304 Not Modified. Save raw bytes to `data/raw/<doc_id>/<hash8>.<ext>`.
3. **Detect change.** Hash the bytes. Same hash as the current version: mark unchanged and stop for this document. New hash: create version n+1.
4. **Parse.** PDF to Markdown with page markers; HTML to main text. Store the parsed text so chunking experiments do not re-parse.
5. **Chunk.** A `Chunker` interface with two strategies. Baseline: fixed size (for example 500 tokens, 75 overlap). Structure-aware: split on headings, never split a table or a list item, merge tiny sections, cap at a maximum size.
6. **Embed.** Prepend the title and heading path, embed in batches, and cache vectors by chunk text hash so re-chunking only embeds new text.
7. **Swap atomically.** In one transaction: write the new version's chunks to the catalog and FTS5, upsert vectors, mark the old version not current and delete its vectors. A failure rolls back, leaving the old version live.
8. **Record the run.** Write an IngestRun row and print a summary table.

**Rules**

- **Idempotent:** running ingest twice in a row changes nothing the second time. A test enforces this.
- **One bad source never stops the run.** Log the error on that document, keep the old version, and exit with a non-zero code if anything failed.
- **Check each site's terms and robots.txt** before automated fetching. Anything disallowed is downloaded by hand and listed with local_path.
- **Commands:** `rebate-rag ingest` (all), `--doc-id X` (one), `--force` (re-process even if unchanged), `--dry-run` (report what would change).

## Retrieval, routing and generation

Numbers and rules go to code; explanations go to RAG. Every retrieval setting lives in config, so an experiment is a new YAML file, not a code change.

**Routing (V1)**

The page itself does most of the routing. The form (ZIP, utility, household size, income band) calls the eligibility engine directly. The question box calls RAG, with the form's utility applied as a metadata filter. One rule-based check sits in front of RAG: a question asking "am I eligible" or "do I qualify" gets the eligibility list plus a pointer to the form, because RAG should not compute eligibility. V3 replaces this check with an LLM classifier that returns a structured label, judged against labeled questions in the eval set.

**Eligibility engine**

- Pure functions: `eligible_programs(household, programs) -> list[ProgramMatch]`.
- Each match explains itself: which rules passed, which failed, and the source_doc_id behind each rule.
- Programs with status `fully_reserved` or `closed` are still shown, labeled with their status and date, because "you would qualify, but funds ran out on Feb 24, 2026" is useful.
- Covered by table-driven unit tests: one case per rule type and each boundary (exactly at the income limit, one dollar over).

**Retriever** (each step switched on by config)

1. **Filter:** `is_current = true`, utility matches the user's utility or `statewide`, audience matches. Superseded documents are excluded unless the question asks about history.
2. **Vector search:** top 30 by cosine similarity.
3. **Keyword search:** top 30 from SQLite FTS5 (BM25 ranking). Catches exact terms such as "HEEHRA", "ESA" or a model number.
4. **Fuse:** RRF (Reciprocal Rank Fusion), which combines the two ranked lists by position, so neither score scale needs tuning.
5. **Rerank:** a cross-encoder re-scores the fused candidates; keep the top 5.
6. **Return** chunks with scores and the stage that found each one, so eval can explain misses.

The baseline (M2) uses step 1 and step 2 only, with k = 5. M4 adds steps 3 to 5 one at a time.

**Answer generation**

- Prompt template in `prompts/answer_v1.md`, versioned. Its rules: answer only from the numbered context; cite each claim as \[n\]; if a cited source has program_status `fully_reserved` or `closed`, say so with its status_as_of date; if the context does not answer the question, say so and point to the program's official page.
- Each context chunk is labeled with its number, title, page, status and "as of" date.
- The model returns structured output: `{answer, citations: [n], answerable: bool}`.
- **Citation check (code, not the model):** every \[n\] must refer to a chunk that was actually retrieved; an answer with an invalid or missing citation is replaced by a safe fallback. This is the guard against made-up sources.
- Temperature 0. Log the prompt version, model ID, chunk IDs, token counts and latency for every answer.
- A short notice under every answer: information comes from public program documents; confirm with the program before buying equipment.

## Evaluation

Retrieval and answers are scored separately on about 40 labeled questions, and every config change gets one logged row. That separation tells you where a failure lives: wrong chunk means fix chunking or search; right chunk but wrong answer means fix the prompt.

**Question record** (one JSON object per line in `eval/questions.*.jsonl`)

```json
{"id": "q017",
 "question": "Can I still get a HEEHRA rebate for a heat pump?",
 "category": "stale_status",
 "filters": {"utility": "PGE"},
 "gold_doc_ids": ["techclean-heehra-rebates"],
 "gold_evidence": "single-family rebates are fully reserved",
 "expected_answer": "No. Fully reserved as of Feb 24, 2026.",
 "answerable": true}
```

`gold_evidence` is a short phrase from the source rather than a chunk ID, so the label survives re-chunking: a retrieved chunk counts as a hit when it belongs to a gold document and contains the evidence phrase.

**Question mix** (about 40 in total)

| Category | Share | Example |
| --- | --- | --- |
| How-to and paperwork | 35% | What documents do I need for this rebate? |
| Program facts | 20% | Who runs this program, and what does it cover? |
| Stale status | 15% | Can I still get X? |
| Exact terms | 15% | Questions naming a program code or measure |
| Unanswerable | 15% | Questions the corpus cannot answer; the right response is "I don't know" |

**Split:** about 30 development questions you tune against, and about 10 test questions you write at the same time and do not look at again until M4 picks a final config. Running the test set only once keeps the reported number honest.

**Metrics**

- Retrieval: hit rate at 1, 3 and 5; MRR (Mean Reciprocal Rank, which rewards putting the right chunk first).
- Answers: correctness against expected_answer and faithfulness (every claim supported by retrieved text), both graded by an LLM judge with a fixed rubric, plus your own hand check of 10 random answers per run to confirm the judge agrees with you.
- Behavior: refusal accuracy on unanswerable questions, stale-status accuracy, citation validity rate.
- Cost and speed: tokens and latency per question, p50 and p95 (50th and 95th percentiles).

**Running it**

- `rebate-rag eval --config config/experiments/hybrid.yaml --split dev`
- Each run writes `eval/runs/<timestamp>_<config-hash>.json` with per-question results, and appends one summary row to `docs/experiments.md` (date, git commit, config, the metrics above, one-line note).
- Change one variable per run. The experiments table becomes your resume evidence: "raised hit rate at 5 from X% to Y% by adding hybrid search".
- Cache LLM and judge responses by input hash so re-scoring an old run costs nothing.

## Interface

One page with two panels, specified in `docs/DESIGN.md`. It has no eligibility or answer logic of its own: every action calls `service.py`.

- **Left panel, "Find programs":** ZIP code, utility (pre-filled from ZIP, user confirms), household size, income band. Submit shows program cards: name, what it covers, status badge (Open, Waitlist, Fully reserved, Closed) with its "as of" date, why the household qualifies or not, and an Apply link.
- **Right panel, "Ask a question":** a text box and the answer, with numbered citations. Each citation expands to the source title, page, date and a link to the original.
- **States to handle:** ZIP outside PG&E territory (say so, no results), no matching programs, model or network error (friendly message, details in logs), and "I don't know" answers (show the official program link instead).
- **Footer:** data last refreshed on (latest IngestRun date), and the notice that this is not an official utility tool.
- **Debug toggle** (off by default): shows retrieved chunks with scores, so a demo can show how retrieval works.

## Engineering practices

Treat this like a team codebase even though you are the only developer: small pull requests, automated checks, and written decisions. That habit is what reviewers notice.

**Git workflow**

- `main` is always green and runnable. Work happens on short branches named by milestone and task, for example `m2/naive-retriever`.
- One pull request per task, merged with squash. The PR (pull request) description says what changed, how it was tested, and any eval result.
- Commit messages follow Conventional Commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`), which makes the history readable.
- Tag each finished milestone (`v0.1.0` after M1, up to `v1.0.0` after M6).

**Testing** (the pyramid: many fast unit tests, few slow ones)

| Level | What | Rules |
| --- | --- | --- |
| Unit | Eligibility rules, chunkers, RRF fusion, citation check, manifest validation | No network, no models; under 5 seconds total |
| Integration | Ingest a 3-document fixture corpus into a temporary folder, then retrieve and answer with a fake LLM | Uses a tiny real embedding model or a deterministic fake; marked `@pytest.mark.integration` |
| Evaluation | The full eval set against real models | Run by hand or on a schedule, never as a CI gate |

- Write the test first for logic with clear rules (eligibility, change detection, citation check). It is the fastest way to know the code is right.
- Fixtures are small files you create, so tests never depend on a live website.
- Coverage target: 85% or higher for `programs/`, `ingest/`, `retrieve/` and `generate/citations.py`. Do not chase coverage on the UI.

**Continuous integration** (`.github/workflows/ci.yml`, on every push and pull request)

1. `uv sync --locked`
2. `ruff check` and `ruff format --check`
3. `mypy src` in strict mode
4. `pytest` (unit and integration tests) with a coverage report
5. Validate `programs.json` and `sources.yaml` against their schemas

**Configuration and secrets**

- All tunable values live in `config/*.yaml`, loaded into a typed Settings object. No magic numbers in code.
- Secrets come only from environment variables or a local `.env` file, which is gitignored. `.env.example` lists the names with no values.
- Every eval run and ingest run records the hash of its resolved config, so any result can be reproduced.

**Logging and errors**

- Standard `logging` with one JSON line per event in files and readable lines in the terminal; never `print` in library code.
- Custom exceptions per module (`FetchError`, `ParseError`, `CitationError`) so callers can handle each case on purpose.

**Decisions and docs**

- An ADR (architecture decision record) in `docs/adr/` for each choice that would be expensive to reverse: one page with context, decision, alternatives and consequences. Start with 0001 Chroma for vectors, 0002 eligibility in code not RAG, 0003 local embedding model.
- The README stays current: what it does, a screenshot, quickstart in five commands, the architecture diagram and the experiments results table.
- Docstrings on public functions; type hints everywhere.

## Milestones

Seven milestones, built in order, each ending in a check you can run rather than a feeling of done. The structured eligibility path comes before RAG because it is simpler, fully testable, and already a useful product.

| Milestone | Work | Done when |
| --- | --- | --- |
| M0 Foundation | Scaffold, tooling, CI, CLAUDE.md | CI passes lint, types and tests on main; rebate-rag --help runs from a fresh clone |
| M1 Program finder | Curated programs, eligibility rules | Every rule type has passing unit tests; UI lists eligible programs with status and date |
| M2 Naive RAG | Fixed chunks, vectors, cited answers | ask returns cited answers for 5 smoke questions; Every citation points to a retrieved chunk |
| M3 Evaluation baseline | 40 labeled questions, harness, log | Baseline scores logged for the dev set; Test set stays sealed until M4 picks a config |
| M4 Better retrieval | Structured chunks, hybrid, rerank | Each change logged as its own eval row; Winning config confirmed once on the test set |
| M5 Fresh ingestion | Hashes, versions, superseded docs | A no-change rerun re-embeds 0 chunks; A changed doc replaces only its own chunks |
| M6 Ship V1 | README results, demo, v1.0.0 tag | Fresh clone to working demo in 10 minutes; Resume bullet backed by a logged metric |

M3 is the hinge: nothing in M4 counts unless it moves a logged score. Content hashes are stored from M2 onward, even though full incremental logic waits until M5, so no data has to be migrated later.

**M0 Foundation**

- [ ] Create `pyproject.toml` with uv; add ruff, mypy, pytest and pre-commit
- [ ] Add the `src/rebate_rag` package skeleton, a Typer CLI with `--help`, and the Settings loader
- [ ] Add the CI workflow, `.gitignore`, `.env.example`, CLAUDE.md, a README stub and `docs/SPEC.md`
- [ ] Write ADRs 0001 to 0003

**M1 Program finder**

- [ ] Define the Program model and JSON Schema; validate `programs.json` in CI
- [ ] Curate 8 to 12 V1 programs from the starter sources, each fact linked to a source_doc_id
- [ ] Build the eligibility engine with table-driven tests
- [ ] Build the FastAPI page, split panels, form and program cards

**M2 Naive RAG**

- [ ] Convert the spreadsheet's V1 rows into `sources.yaml`
- [ ] Fetch, parse, fixed-size chunking, embedding and Chroma upsert, with hashes recorded from day one
- [ ] Retriever (filters plus vector top 5), answer prompt v1 and the citation check
- [ ] `rebate-rag ask` and the question panel

**M3 Evaluation baseline**

- [ ] Write 30 dev and 10 test questions with gold documents and evidence phrases
- [ ] Build metrics, the judge rubric, run files and `docs/experiments.md`
- [ ] Record the baseline and hand-check 10 answers against the judge

**M4 Better retrieval** (one pull request and one eval row each)

- [ ] Structure-aware chunker
- [ ] FTS5 keyword search plus RRF fusion
- [ ] Cross-encoder reranker
- [ ] Pick the best config on dev, run the test set once, record it in an ADR

**M5 Fresh ingestion**

- [ ] Versioning, atomic swap, superseded handling and the IngestRun table
- [ ] Integration tests for idempotency and change detection
- [ ] Status badges and the "data last refreshed" footer

**M6 Ship V1**

- [ ] README with screenshot, diagram, quickstart and results table
- [ ] A short demo video or GIF; tag `v1.0.0`
- [ ] Optional: Dockerfile and a hosted demo

## Working with Claude Code

Give Claude Code one milestone task at a time, with this spec in the repo and a short CLAUDE.md, and review every diff before merging. You stay the architect; Claude Code types.

**Setup, once**

1. Export this doc as Markdown to `docs/SPEC.md` and commit it.
2. Create `CLAUDE.md` at the repo root with the content below. Keep it under about 60 lines; it is read at the start of every session.
3. Ask Claude Code to do M0 (scaffold) and review the result line by line, since every later task builds on it.

```markdown
# Rebate RAG
Energy efficiency program finder: eligibility rules + cited RAG. Full spec: docs/SPEC.md.

## Commands
- uv sync                      # install
- uv run pytest                # tests
- uv run ruff check --fix . && uv run ruff format .
- uv run mypy src
- uv run rebate-rag ingest | ask "..." | eval --split dev
- uv run uvicorn app.main:app --reload

## Rules
- UI, CLI and eval call service.py only.
- Eligibility is computed in code, never by the LLM.
- External services sit behind Protocols in index/ and generate/llm.py; tests use fakes, never the network.
- Settings come from config/*.yaml; no hard-coded numbers.
- Never commit .env, data/raw/ or data/index/.
- Do not open or edit eval/questions.test.jsonl.
- Before saying a task is done: tests, ruff and mypy all pass.
```

**Loop for each task**

1. Start a fresh session per task so context stays focused.
2. Ask for a plan first (plan mode), naming the spec section: "Read docs/SPEC.md, Ingestion pipeline, stage 3. Propose a plan for change detection with tests. Do not write code yet." Push back on the plan before approving it.
3. Ask for tests first, watch them fail, then ask for the implementation.
4. Run the checks yourself and read the diff. Ask "why" about anything you would not be able to explain in an interview.
5. Commit on a branch, open a pull request, let CI pass, merge.
6. When a decision changes, update docs/SPEC.md or add an ADR in the same pull request, so the spec never drifts from the code.

**Good habits**

- Be specific about scope: "only touch src/rebate_rag/ingest/ and its tests".
- Point at examples: "follow the pattern in programs/eligibility.py".
- When it struggles twice on the same thing, stop, explain the concept back to yourself, then give a smaller task. That is also how you learn the material instead of just collecting code.

## Risks and open questions

The biggest risk is stale or wrong program facts, so the design treats freshness and citations as features rather than polish.

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Program status changes after ingest | Confident answers about closed rebates | status_as_of on every answer; V2 scheduled re-fetch; stale-status questions in the eval set |
| PDF tables parse badly | Income limits split across chunks | Structure-aware chunking keeps tables whole; eligibility numbers come from programs.json, not chunks |
| LLM cites a source that does not support the claim | Plausible but wrong answers | Code-level citation check; faithfulness metric; hand checks of judge scores |
| Overfitting to 30 dev questions | Inflated results | Sealed test set, run once |
| Sites block or change URLs | Ingest failures | Per-document error handling; local_path fallback; old version stays live |
| Scope creep into V2 to V4 | V1 never ships | Milestone gates; anything new goes to a backlog issue |
| API (application programming interface) cost during eval | Surprise bills | Local embeddings; response cache; a fast, cheap model for development runs |

**Open questions**

- [ ] Income input: bands as a percent of AMI (Area Median Income) or FPL (Federal Poverty Level), or dollar bands by household size? Check how each V1 program states its limit, then pick one format for `income_rule`.
- [ ] Which ZIP-to-utility source covers PG&E territory, including areas served by community choice aggregators?
- [ ] Which embedding and reranker models? Compare two on the dev set during M4 and record the choice in an ADR.
- [ ] Should the public README show the experiments table with absolute numbers, or only the improvements?
- [ ] License for the code (MIT is a common choice for portfolio projects).
