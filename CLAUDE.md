# Rebate RAG
Energy efficiency program finder: eligibility rules + cited RAG. Full spec: docs/SPEC.md.

## Commands
- uv sync                      # install
- uv run pytest                # tests
- uv run ruff check --fix . && uv run ruff format .
- uv run mypy src app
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
- Building or changing anything in app/? Read docs/DESIGN.md first.
