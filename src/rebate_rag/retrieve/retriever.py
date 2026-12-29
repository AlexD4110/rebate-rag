"""Metadata filters, then vector search, optionally fused with keyword search."""

from rebate_rag.generate.status import says_unavailable
from rebate_rag.index.catalog import Catalog
from rebate_rag.index.embedder import Embedder
from rebate_rag.index.vectors import VectorStore
from rebate_rag.models import Record
from rebate_rag.retrieve.fusion import reciprocal_rank_fusion
from rebate_rag.retrieve.rerank import Reranker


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
        self,
        embedder: Embedder,
        store: VectorStore,
        catalog: Catalog,
        top_k: int,
        mode: str = "vector",
        candidates: int = 30,
        rrf_k: int = 60,
        reranker: Reranker | None = None,
    ) -> None:
        self._reranker = reranker
        self._embedder, self._store, self._catalog = embedder, store, catalog
        self._top_k, self._mode = top_k, mode
        self._candidates, self._rrf_k = candidates, rrf_k

    def _rank(self, question: str, utilities: list[str]) -> list[tuple[str, float]]:
        hybrid = self._mode == "hybrid"
        # A reranker needs a wider pool to choose from than the final answer does.
        keep = self._candidates if self._reranker else self._top_k
        vector = self._store.query(
            self._embedder.embed_query(question),
            self._candidates if hybrid else keep,
            utilities,
            "homeowner",
        )
        if not hybrid:
            return vector
        keyword = self._catalog.keyword_search(question, self._candidates, utilities, "homeowner")
        rankings = [[chunk_id for chunk_id, _ in hits] for hits in (vector, keyword)]
        return reciprocal_rank_fusion(rankings, self._rrf_k)[:keep]

    def _load(self, chunk_id: str, score: float, stage: str) -> RetrievedChunk | None:
        # The catalog is the authority: vectors it no longer lists are ignored.
        if not (record := self._catalog.chunk(chunk_id)):
            return None
        chunk, document = record
        return RetrievedChunk(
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
            stage=stage,
        )

    def with_status_evidence(self, found: list[RetrievedChunk]) -> list[RetrievedChunk]:
        """Add the passage that states a reserved or closed status, if it was not retrieved.

        The status label alone is not citable; the reader needs the words on the page.
        """
        extra = []
        for doc_id in dict.fromkeys(
            c.doc_id for c in found if c.program_status in ("fully_reserved", "closed")
        ):
            if any(c.doc_id == doc_id and says_unavailable(c.text) for c in found):
                continue
            for chunk_id in self._catalog.document_chunk_ids(doc_id):
                chunk = self._load(chunk_id, 0, "status")
                if chunk and says_unavailable(chunk.text):
                    extra.append(chunk)
                    break
        return found + extra

    def retrieve(self, question: str, utility: str) -> list[RetrievedChunk]:
        utilities = ["statewide"] if utility == "OTHER" else [utility, "statewide"]
        hits = self._rank(question, utilities)
        found = [c for chunk_id, score in hits if (c := self._load(chunk_id, score, self._mode))]
        if self._reranker and found:
            return self._rerank(self._reranker, question, found)
        return found

    def _rerank(
        self, reranker: Reranker, question: str, found: list[RetrievedChunk]
    ) -> list[RetrievedChunk]:
        scores = reranker.score(question, [f"{c.title}\n{c.text}" for c in found])
        ordered = sorted(zip(scores, found, strict=True), key=lambda pair: pair[0], reverse=True)
        return [
            chunk.model_copy(update={"score": score, "stage": "rerank"})
            for score, chunk in ordered[: self._top_k]
        ]
