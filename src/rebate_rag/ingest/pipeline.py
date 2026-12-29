"""Manifest rows to searchable chunks. A rerun with no changes does no embedding work."""

import hashlib
import logging
from datetime import UTC, datetime
from pathlib import Path

from rebate_rag.index.catalog import Catalog, Chunk, DocumentVersion, IngestRun
from rebate_rag.index.embedder import Embedder
from rebate_rag.index.vectors import VectorRecord, VectorStore
from rebate_rag.ingest.chunk import Chunker, FixedSizeChunker, StructuredChunker, TextChunk
from rebate_rag.ingest.fetch import Fetcher, FetchError, FetchResult
from rebate_rag.ingest.manifest import SourceRow
from rebate_rag.ingest.parse import ParseError, parse

log = logging.getLogger(__name__)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Pipeline:
    def __init__(
        self,
        catalog: Catalog,
        store: VectorStore,
        embedder: Embedder,
        fetcher: Fetcher,
        *,
        raw_dir: Path,
        root: Path,
        chunk_size: int,
        overlap: int,
        config_hash: str,
        strategy: str = "fixed",
    ) -> None:
        self._strategy = strategy
        self._catalog, self._store = catalog, store
        self._embedder, self._fetcher = embedder, fetcher
        self._raw_dir, self._root = raw_dir, root
        self._chunk_size, self._overlap = chunk_size, overlap
        self._config_hash = config_hash

    def run(
        self, rows: list[SourceRow], force: bool = False, dry_run: bool = False, full: bool = True
    ) -> IngestRun:
        """Index `rows`. A full run also retires documents that are no longer among them."""
        started = datetime.now(UTC)
        counts = dict.fromkeys(
            (
                "fetched",
                "unchanged",
                "changed",
                "failed",
                "chunks_added",
                "chunks_removed",
                "retired",
            ),
            0,
        )
        errors: list[str] = []
        others = self._catalog.other_embedding_models(
            self._embedder.model_name, excluding={row.doc_id for row in rows}
        )
        if others and not full:  # a full run retires whatever it does not rebuild
            raise ValueError(
                f"the index also uses {sorted(others)}; run a full ingest to change models"
            )
        for row in rows:
            try:
                self._ingest(row, counts, force, dry_run)
            # One bad source never stops the run, whatever a parser or model throws.
            except Exception as error:
                if not isinstance(error, (FetchError, ParseError, OSError)):
                    log.exception("ingest_crashed", extra={"doc_id": row.doc_id})
                counts["failed"] += 1
                errors.append(f"{row.doc_id}: {error}")
        if full:
            self._retire({row.doc_id for row in rows}, counts, dry_run)
        if not dry_run:
            # Vectors the catalog does not list are left from an interrupted run.
            self._store.delete(sorted(self._store.ids() - self._catalog.all_chunk_ids()))
        run = IngestRun.model_validate(
            counts
            | {
                "started_at": started,
                "finished_at": datetime.now(UTC),
                "config_hash": self._config_hash,
                "errors": errors,
                "full": full,
            }
        )
        if not dry_run:
            self._catalog.record_run(run)
        return run

    def _retire(self, listed: set[str], counts: dict[str, int], dry_run: bool) -> None:
        # An empty list is more likely a mistake than a wish to erase everything.
        if not listed:
            return
        for doc_id in sorted(self._catalog.current_doc_ids() - listed):
            old_ids = self._catalog.chunk_ids(doc_id)
            counts["retired"] += 1
            counts["chunks_removed"] += len(old_ids)
            if not dry_run:
                self._catalog.retire(doc_id)
                self._store.delete(old_ids)

    def _fingerprint(self, row: SourceRow) -> str:
        """Everything besides the file's bytes that changes what gets indexed."""
        parts = [
            row.model_dump_json(),
            self._embedder.model_name,
            str(self._chunk_size),
            str(self._overlap),
            self._strategy,
        ]
        return _sha256("\n".join(parts).encode())

    def _ingest(self, row: SourceRow, counts: dict[str, int], force: bool, dry_run: bool) -> None:
        old = self._catalog.current(row.doc_id)
        fingerprint = self._fingerprint(row)
        same_setup = old is not None and old.fingerprint == fingerprint and not force
        # Only ask "has it changed?" when an unchanged answer would let us stop.
        result = self._load(row, old if same_setup else None)
        counts["fetched"] += result.content is not None
        if result.content is None or (
            same_setup and old and old.content_hash == _sha256(result.content)
        ):
            counts["unchanged"] += 1
            return
        content_hash = _sha256(result.content)
        pages = parse(result.content)
        # Many sites change tokens or timestamps on every request. Only new text is a change.
        text_hash = _sha256("\f".join(page.text for page in pages).encode())
        if same_setup and old and old.text_hash == text_hash:
            counts["unchanged"] += 1
            return
        tokenize = self._embedder.token_spans
        chunker: Chunker = (
            StructuredChunker(self._chunk_size, tokenize)
            if self._strategy == "structured"
            else FixedSizeChunker(self._chunk_size, self._overlap, tokenize)
        )
        pieces = chunker.chunk(pages)
        counts["changed"] += 1
        old_ids = self._catalog.chunk_ids(row.doc_id)
        counts["chunks_added"] += len(pieces)
        counts["chunks_removed"] += len(old_ids)
        if dry_run:
            return
        self._save_raw(row.doc_id, content_hash, result.content)
        version = (
            self._catalog.last_version(row.doc_id) + 1
            if old is None
            else old.version + (old.text_hash != text_hash)
        )
        document = DocumentVersion(
            doc_id=row.doc_id,
            version=version,
            url=row.url,
            publisher=row.publisher,
            title=row.title,
            audience=row.audience,
            utility=list(row.utility),
            program_ids=row.program_ids,
            program_status=row.program_status,
            status_as_of=row.status_as_of.isoformat() if row.status_as_of else None,
            superseded_by=row.superseded_by,
            fetched_at=datetime.now(UTC).isoformat(),
            content_hash=content_hash,
            text_hash=text_hash,
            fingerprint=fingerprint,
            etag=result.etag,
            last_modified=result.last_modified,
        )
        # Ids differ whenever the content or setup does, so writing new vectors never
        # overwrites the ones still answering.
        build = _sha256("\f".join([fingerprint, *(p.text for p in pieces)]).encode())[:8]
        chunks = [
            self._chunk_record(document, build, ordinal, piece)
            for ordinal, piece in enumerate(pieces)
        ]
        vectors = self._embed(row.title, chunks)
        # New vectors first: they are invisible until the catalog lists them, so a failure
        # at any point leaves the old version answering.
        new_ids = [chunk.chunk_id for chunk in chunks]
        self._store.upsert(
            [
                VectorRecord(
                    chunk_id=chunk_id,
                    vector=vector,
                    utility=document.utility,
                    audience=document.audience,
                    superseded=document.superseded_by is not None,
                )
                for chunk_id, vector in zip(new_ids, vectors, strict=True)
            ]
        )
        self._catalog.replace(document, chunks)
        self._store.delete([chunk_id for chunk_id in old_ids if chunk_id not in new_ids])

    def _load(self, row: SourceRow, unchanged_since: DocumentVersion | None) -> FetchResult:
        if row.local_path:
            return FetchResult(content=(self._root / row.local_path).read_bytes())
        assert row.url  # the manifest requires one of the two
        etag = unchanged_since.etag if unchanged_since else None
        modified = unchanged_since.last_modified if unchanged_since else None
        return self._fetcher.fetch(row.url, etag, modified)

    def _save_raw(self, doc_id: str, content_hash: str, content: bytes) -> None:
        suffix = "pdf" if content.startswith(b"%PDF") else "html"
        path = self._raw_dir / doc_id / f"{content_hash[:8]}.{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def _chunk_record(
        self, document: DocumentVersion, build: str, ordinal: int, piece: TextChunk
    ) -> Chunk:
        return Chunk(
            chunk_id=f"{document.doc_id}@{build}#{ordinal}",
            doc_id=document.doc_id,
            version=document.version,
            embedding_model=self._embedder.model_name,
            **piece.model_dump(),
        )

    def _embed(self, title: str, chunks: list[Chunk]) -> list[list[float]]:
        model = self._embedder.model_name
        texts = [f"{title}\n{chunk.heading_path}\n{chunk.text}" for chunk in chunks]
        keys = [_sha256(text.encode()) for text in texts]
        found = {key: self._catalog.cached_vector(model, key) for key in keys}
        missing = {key: text for key, text in zip(keys, texts, strict=True) if found[key] is None}
        if missing:
            new = dict(
                zip(missing, self._embedder.embed_documents(list(missing.values())), strict=True)
            )
            self._catalog.cache_vectors(model, new)
            found |= new
        return [vector for key in keys if (vector := found[key]) is not None]
