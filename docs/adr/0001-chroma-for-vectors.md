# 0001: Chroma for vectors

Status: accepted

## Context
V1 runs locally on one machine and needs vector search with metadata filters (utility,
audience, is_current), without running a server.

## Decision
Use Chroma in persistent local mode, behind a `VectorStore` protocol. SQLite holds the catalog
and the FTS5 keyword index.

## Alternatives
- pgvector: needs a PostgreSQL server; more setup than a local demo justifies.
- Databricks Vector Search: hosted, paid, and not runnable from a fresh clone.
- sqlite-vec or FAISS: would leave more filtering and persistence code to write ourselves.

## Consequences
Two stores must stay consistent. SQLite transactions do not cover Chroma, so the "atomic swap"
in the ingestion pipeline needs an explicit order and cleanup step, to be designed in M5.
Moving to a hosted store in V5 means one new adapter.
