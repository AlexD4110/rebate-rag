"""SQLite catalog: documents, versions, chunks, ingest runs and an embedding cache."""

import json
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from pydantic import Field

from rebate_rag.models import Record

_SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT, version INTEGER, content_hash TEXT, fingerprint TEXT,
    etag TEXT, last_modified TEXT, is_current INTEGER, data TEXT,
    PRIMARY KEY (doc_id, version));
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY, doc_id TEXT, version INTEGER, embedding_model TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS runs (run_id INTEGER PRIMARY KEY, finished_at TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS embeddings (
    model TEXT, text_hash TEXT, vector TEXT, PRIMARY KEY (model, text_hash));
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_id UNINDEXED, doc_id UNINDEXED, body, tokenize = 'porter unicode61');
"""

# The document title and heading path are searchable along with the text.
_INDEX_CHUNKS = """
INSERT INTO chunks_fts
SELECT c.chunk_id, c.doc_id, json_extract(d.data, '$.title') || ' ' ||
    json_extract(c.data, '$.heading_path') || ' ' || json_extract(c.data, '$.text')
FROM chunks c JOIN documents d ON d.doc_id = c.doc_id AND d.version = c.version
"""
# Words that match nearly everything and would drown the ones that matter.
_STOPWORDS = frozenset(
    """a an and are as at be by can do does for from get has have how i if in is it me much my
    of on or per the there this to was what when which who will with you your""".split()  # noqa: SIM905
)


class DocumentVersion(Record):
    doc_id: str
    version: int
    url: str | None
    publisher: str
    title: str
    audience: str
    utility: list[str]
    program_ids: list[str]
    program_status: str | None
    status_as_of: str | None
    superseded_by: str | None
    fetched_at: str
    content_hash: str
    text_hash: str  # of the parsed text
    fingerprint: str
    etag: str | None
    last_modified: str | None


class Chunk(Record):
    chunk_id: str
    doc_id: str
    version: int
    text: str
    heading_path: str
    page_start: int | None
    page_end: int | None
    token_count: int
    embedding_model: str


class IngestRun(Record):
    started_at: datetime
    finished_at: datetime
    config_hash: str
    fetched: int = 0
    unchanged: int = 0
    changed: int = 0
    failed: int = 0
    chunks_added: int = 0
    chunks_removed: int = 0
    retired: int = 0  # documents dropped because the manifest no longer lists them
    full: bool = True  # covered the whole manifest, not one document
    errors: list[str] = Field(default_factory=list)


class Catalog:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._path = path
        with self._connect() as db:
            db.executescript(_SCHEMA)
            # An index built before keyword search existed is filled from its chunks.
            if not db.execute("SELECT 1 FROM chunks_fts LIMIT 1").fetchone():
                db.execute(_INDEX_CHUNKS)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path)
        try:
            with db:  # one transaction
                yield db
        finally:
            db.close()

    def current(self, doc_id: str) -> DocumentVersion | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT data FROM documents WHERE doc_id = ? AND is_current = 1", (doc_id,)
            ).fetchone()
        return DocumentVersion.model_validate_json(row[0]) if row else None

    def chunk_ids(self, doc_id: str) -> list[str]:
        with self._connect() as db:
            rows = db.execute("SELECT chunk_id FROM chunks WHERE doc_id = ?", (doc_id,))
            return [row[0] for row in rows]

    def chunk(self, chunk_id: str) -> tuple[Chunk, DocumentVersion] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT c.data, d.data FROM chunks c JOIN documents d "
                "ON d.doc_id = c.doc_id AND d.version = c.version "
                "WHERE c.chunk_id = ? AND d.is_current = 1",
                (chunk_id,),
            ).fetchone()
        if not row:
            return None
        return Chunk.model_validate_json(row[0]), DocumentVersion.model_validate_json(row[1])

    def keyword_search(
        self, question: str, k: int, utilities: list[str], audience: str
    ) -> list[tuple[str, float]]:
        """The best current chunks by BM25 as (chunk_id, score), higher is better."""
        words = [w for w in re.findall(r"\w+", question.casefold()) if w not in _STOPWORDS]
        if not words:
            return []
        match = " OR ".join(f'"{word}"' for word in dict.fromkeys(words))
        marks = ", ".join("?" * len(utilities))
        query = (
            "SELECT f.chunk_id, -bm25(chunks_fts) FROM chunks_fts f "
            "JOIN chunks c ON c.chunk_id = f.chunk_id "
            "JOIN documents d ON d.doc_id = c.doc_id AND d.version = c.version "
            "WHERE chunks_fts MATCH ? AND d.is_current = 1 "
            "AND json_extract(d.data, '$.audience') = ? "
            "AND json_extract(d.data, '$.superseded_by') IS NULL "
            "AND EXISTS (SELECT 1 FROM json_each(d.data, '$.utility') "
            f"WHERE value IN ({marks})) "
            "ORDER BY bm25(chunks_fts), f.chunk_id LIMIT ?"
        )
        with self._connect() as db:
            rows = db.execute(query, (match, audience, *utilities, k))
            return [(row[0], row[1]) for row in rows]

    def last_version(self, doc_id: str) -> int:
        with self._connect() as db:
            row = db.execute("SELECT max(version) FROM documents WHERE doc_id = ?", (doc_id,))
            return row.fetchone()[0] or 0

    def current_doc_ids(self) -> set[str]:
        with self._connect() as db:
            rows = db.execute("SELECT doc_id FROM documents WHERE is_current = 1")
            return {row[0] for row in rows}

    def all_chunk_ids(self) -> set[str]:
        with self._connect() as db:
            return {row[0] for row in db.execute("SELECT chunk_id FROM chunks")}

    def retire(self, doc_id: str) -> None:
        """Take a document out of the corpus. Its version history stays."""
        with self._connect() as db:
            db.execute("UPDATE documents SET is_current = 0 WHERE doc_id = ?", (doc_id,))
            db.execute("DELETE FROM chunks WHERE doc_id = ?", (doc_id,))
            db.execute("DELETE FROM chunks_fts WHERE doc_id = ?", (doc_id,))

    def document_chunk_ids(self, doc_id: str) -> list[str]:
        """A document's chunk ids in reading order."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT chunk_id FROM chunks WHERE doc_id = ? ORDER BY rowid", (doc_id,)
            )
            return [row[0] for row in rows]

    def texts(self) -> dict[str, list[str]]:
        """Current chunk texts by document."""
        found: dict[str, list[str]] = {}
        with self._connect() as db:
            query = "SELECT doc_id, json_extract(data, '$.text') FROM chunks"
            for doc_id, text in db.execute(query):
                found.setdefault(doc_id, []).append(text)
        return found

    def other_embedding_models(self, model: str, excluding: set[str]) -> set[str]:
        """Models used by documents outside `excluding`."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT DISTINCT doc_id, embedding_model FROM chunks WHERE embedding_model != ?",
                (model,),
            ).fetchall()
        return {used for doc_id, used in rows if doc_id not in excluding}

    def replace(self, document: DocumentVersion, chunks: list[Chunk]) -> None:
        """Make `document` the only current version, with exactly these chunks."""
        with self._connect() as db:
            db.execute("UPDATE documents SET is_current = 0 WHERE doc_id = ?", (document.doc_id,))
            db.execute(
                "INSERT OR REPLACE INTO documents VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
                (
                    document.doc_id,
                    document.version,
                    document.content_hash,
                    document.fingerprint,
                    document.etag,
                    document.last_modified,
                    document.model_dump_json(),
                ),
            )
            db.execute("DELETE FROM chunks WHERE doc_id = ?", (document.doc_id,))
            db.execute("DELETE FROM chunks_fts WHERE doc_id = ?", (document.doc_id,))
            db.executemany(
                "INSERT INTO chunks VALUES (?, ?, ?, ?, ?)",
                [
                    (c.chunk_id, c.doc_id, c.version, c.embedding_model, c.model_dump_json())
                    for c in chunks
                ],
            )
            db.execute(_INDEX_CHUNKS + " WHERE c.doc_id = ?", (document.doc_id,))

    def cached_vector(self, model: str, text_hash: str) -> list[float] | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT vector FROM embeddings WHERE model = ? AND text_hash = ?",
                (model, text_hash),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def cache_vectors(self, model: str, vectors: dict[str, list[float]]) -> None:
        with self._connect() as db:
            db.executemany(
                "INSERT OR REPLACE INTO embeddings VALUES (?, ?, ?)",
                [(model, key, json.dumps(vector)) for key, vector in vectors.items()],
            )

    def record_run(self, run: IngestRun) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO runs (finished_at, data) VALUES (?, ?)",
                (run.finished_at.isoformat(), run.model_dump_json()),
            )

    def last_refreshed(self) -> datetime | None:
        """When the whole corpus was last checked and at least one document could be read."""
        with self._connect() as db:
            rows = db.execute("SELECT data FROM runs ORDER BY finished_at DESC").fetchall()
        runs = (IngestRun.model_validate_json(row[0]) for row in rows)
        return next((r.finished_at for r in runs if r.full and r.changed + r.unchanged), None)

    def last_finished(self) -> datetime | None:
        with self._connect() as db:
            row = db.execute("SELECT max(finished_at) FROM runs").fetchone()
        return datetime.fromisoformat(row[0]) if row[0] else None
