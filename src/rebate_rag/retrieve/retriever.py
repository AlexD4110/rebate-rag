"""Baseline retrieval: metadata filters, then vector search."""

from rebate_rag.index.catalog import Catalog
from rebate_rag.index.embedder import Embedder
from rebate_rag.index.vectors import VectorStore
from rebate_rag.models import Record


class RetrievedChunk(Record):
    chunk_id: str
    doc_id: str
    text: str
    title: str
    publisher: str
    url: str | None
    fetched_on: str
    program_status: str | None = None
    status_as_of: str | None = None
    page_start: int | None = None
    score: float
    stage: str = "vector"


class Retriever:
    def __init__(
        self, embedder: Embedder, store: VectorStore, catalog: Catalog, top_k: int
    ) -> None:
        self._embedder, self._store, self._catalog = embedder, store, catalog
        self._top_k = top_k

    def retrieve(self, question: str, utility: str) -> list[RetrievedChunk]:
        utilities = ["statewide"] if utility == "OTHER" else [utility, "statewide"]
        hits = self._store.query(
            self._embedder.embed_query(question), self._top_k, utilities, "homeowner"
        )
        found = []
        for chunk_id, score in hits:
            # The catalog is the authority: vectors it no longer lists are ignored.
            if not (record := self._catalog.chunk(chunk_id)):
                continue
            chunk, document = record
            found.append(
                RetrievedChunk(
                    chunk_id=chunk_id,
                    doc_id=chunk.doc_id,
                    text=chunk.text,
                    title=document.title,
                    publisher=document.publisher,
                    url=document.url,
                    fetched_on=document.fetched_at[:10],
                    program_status=document.program_status,
                    status_as_of=document.status_as_of,
                    page_start=chunk.page_start,
                    score=score,
                )
            )
        return found
