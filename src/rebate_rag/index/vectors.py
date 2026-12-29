"""Vector storage with the filters retrieval needs."""

from pathlib import Path
from typing import Any, Protocol

import chromadb
from chromadb.config import Settings as ChromaSettings

from rebate_rag.models import Record


class VectorRecord(Record):
    chunk_id: str
    vector: list[float]
    utility: list[str]
    audience: str
    superseded: bool


class VectorStore(Protocol):
    def upsert(self, records: list[VectorRecord]) -> None: ...

    def delete(self, chunk_ids: list[str]) -> None: ...

    def ids(self) -> set[str]: ...

    def query(
        self, vector: list[float], k: int, utilities: list[str], audience: str
    ) -> list[tuple[str, float]]:
        """The closest current chunks as (chunk_id, cosine similarity)."""
        ...


class ChromaStore:
    def __init__(self, path: Path) -> None:
        client = chromadb.PersistentClient(
            path=str(path), settings=ChromaSettings(anonymized_telemetry=False)
        )
        self._collection = client.get_or_create_collection(
            "chunks", configuration={"hnsw": {"space": "cosine"}}, embedding_function=None
        )

    def upsert(self, records: list[VectorRecord]) -> None:
        if not records:
            return
        metadatas: list[Any] = [
            {"audience": record.audience, "superseded": record.superseded}
            | {f"utility_{name}": True for name in record.utility}
            for record in records
        ]
        self._collection.upsert(
            ids=[record.chunk_id for record in records],
            embeddings=[record.vector for record in records],  # type: ignore[arg-type]
            metadatas=metadatas,
        )

    def delete(self, chunk_ids: list[str]) -> None:
        if chunk_ids:
            self._collection.delete(ids=chunk_ids)

    def ids(self) -> set[str]:
        return set(self._collection.get(include=[])["ids"])

    def query(
        self, vector: list[float], k: int, utilities: list[str], audience: str
    ) -> list[tuple[str, float]]:
        matches: list[Any] = [{f"utility_{name}": True} for name in utilities]
        result = self._collection.query(
            query_embeddings=[vector],  # type: ignore[arg-type]
            n_results=k,
            where={
                "$and": [
                    {"audience": audience},
                    {"superseded": False},
                    {"$or": matches} if len(matches) > 1 else matches[0],
                ]
            },
            include=["distances"],
        )
        distances = result["distances"] or [[]]
        return [(i, 1 - d) for i, d in zip(result["ids"][0], distances[0], strict=True)]
