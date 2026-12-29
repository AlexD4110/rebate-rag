"""Ingest a three-document corpus into a temporary folder, then retrieve and answer."""

from datetime import date
from pathlib import Path

import pytest

from rebate_rag.generate.answerer import Answerer
from rebate_rag.index.catalog import Catalog
from rebate_rag.index.vectors import ChromaStore
from rebate_rag.ingest.manifest import SourceRow
from rebate_rag.ingest.pipeline import Pipeline
from rebate_rag.retrieve.retriever import Retriever
from tests.integration.fakes import FakeEmbedder, FakeFetcher, FakeLLM

pytestmark = pytest.mark.integration


def html(title: str, body: str) -> bytes:
    return f"<html><body><article><h1>{title}</h1><p>{body}</p></article></body></html>".encode()


def row(doc_id: str, **changes: object) -> SourceRow:
    data: dict[str, object] = {
        "doc_id": doc_id,
        "url": f"https://example.org/{doc_id}",
        "publisher": "Tester",
        "title": doc_id,
        "audience": "homeowner",
        "utility": ["statewide"],
        "program_ids": [],
        "phase": "v1",
    }
    return SourceRow.model_validate(data | changes)


ROWS = [
    row("heat-pumps", program_status="fully_reserved", status_as_of=date(2026, 2, 24)),
    row("loans", utility=["PGE"]),
    row("old-rates", superseded_by="heat-pumps"),
]
PAGES = {
    "https://example.org/heat-pumps": html(
        "Heat pump rebates", "Heat pump rebates are fully reserved for single family homes."
    ),
    "https://example.org/loans": html(
        "Energy loans", "Low interest loans help homeowners pay for insulation upgrades."
    ),
    "https://example.org/old-rates": html(
        "Old heat pump rates", "Heat pump rebates pay three thousand dollars for homes."
    ),
}


class World:
    def __init__(self, root: Path) -> None:
        self.embedder = FakeEmbedder()
        self.fetcher = FakeFetcher(dict(PAGES))
        self.catalog = Catalog(root / "catalog.sqlite")
        self.store = ChromaStore(root / "chroma")
        self.pipeline = Pipeline(
            self.catalog,
            self.store,
            self.embedder,
            self.fetcher,
            raw_dir=root / "raw",
            root=root,
            chunk_size=8,
            overlap=2,
            config_hash="abc",
        )


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_ingest_then_answer_with_citations(world: World) -> None:
    run = world.pipeline.run(ROWS)
    assert (run.changed, run.failed) == (3, 0)
    retriever = Retriever(world.embedder, world.store, world.catalog, top_k=5)
    chunks = retriever.retrieve("Are heat pump rebates still available?", "PGE")
    assert chunks[0].doc_id == "heat-pumps"
    assert "old-rates" not in {chunk.doc_id for chunk in chunks}  # superseded
    llm = FakeLLM()
    answer = Answerer(llm, "Answer from context.", "v1", "https://example.org").answer(
        "Are heat pump rebates still available?", chunks
    )
    assert answer.citations[0].url == "https://example.org/heat-pumps"
    assert answer.citations[0].date_text == "Status as of February 24, 2026"
    assert "status: fully_reserved as of 2026-02-24" in llm.prompts[0]


def test_utility_filter(world: World) -> None:
    world.pipeline.run(ROWS)
    retriever = Retriever(world.embedder, world.store, world.catalog, top_k=5)
    found = {chunk.doc_id for chunk in retriever.retrieve("insulation loans", "OTHER")}
    assert "loans" not in found


def test_second_run_changes_nothing(world: World) -> None:
    world.pipeline.run(ROWS)
    embedded = len(world.embedder.embedded)
    ids = world.store.ids()
    run = world.pipeline.run(ROWS)
    assert (run.changed, run.unchanged, run.chunks_added) == (0, 3, 0)
    assert len(world.embedder.embedded) == embedded
    assert world.store.ids() == ids


def test_new_bytes_with_the_same_text_are_not_a_change(world: World) -> None:
    world.pipeline.run(ROWS)
    url = "https://example.org/loans"
    world.fetcher.pages[url] = world.fetcher.pages[url].replace(
        b"<body>", b"<body><script>var token = 'new';</script>"
    )
    run = world.pipeline.run(ROWS)
    assert (run.changed, run.unchanged) == (0, 3)


def test_changed_document_replaces_only_its_own_chunks(world: World) -> None:
    world.pipeline.run(ROWS)
    before = world.store.ids()
    world.fetcher.pages["https://example.org/loans"] = html("Energy loans", "Loans are paused.")
    run = world.pipeline.run(ROWS)
    assert (run.changed, run.unchanged) == (1, 2)
    gone, new = before - world.store.ids(), world.store.ids() - before
    assert {chunk_id.split("@")[0] for chunk_id in gone | new} == {"loans"}
    assert world.catalog.current("loans").version == 2  # type: ignore[union-attr]


def test_one_bad_source_keeps_the_old_version(world: World) -> None:
    world.pipeline.run(ROWS)
    before = world.store.ids()
    del world.fetcher.pages["https://example.org/loans"]
    run = world.pipeline.run(ROWS)
    assert (run.failed, run.unchanged) == (1, 2)
    assert "loans" in run.errors[0]
    assert world.store.ids() == before


def test_dry_run_writes_nothing(world: World) -> None:
    run = world.pipeline.run(ROWS, dry_run=True)
    assert run.changed == 3
    assert world.store.ids() == set()
    assert world.catalog.current("loans") is None


def test_pdf_pages_are_recorded(world: World, tmp_path: Path) -> None:
    import pymupdf

    document = pymupdf.open()
    for text in ("First page about insulation.", "Second page about water heaters."):
        document.new_page().insert_text((72, 72), text)
    (tmp_path / "hand.pdf").write_bytes(document.tobytes())
    world.pipeline.run([row("hand", url=None, local_path="hand.pdf")])
    retriever = Retriever(world.embedder, world.store, world.catalog, top_k=5)
    pages = {chunk.page_start for chunk in retriever.retrieve("water heaters", "PGE")}
    assert pages <= {1, 2} and pages


def test_keyword_search_follows_the_current_version(world: World) -> None:
    world.pipeline.run(ROWS)
    url = "https://example.org/loans"

    def found(word: str) -> int:
        return len(world.catalog.keyword_search(word, 5, ["PGE", "statewide"], "homeowner"))

    before = world.catalog.texts()
    word = "zeppelin"
    assert found(word) == 0
    world.fetcher.pages[url] = world.fetcher.pages[url].replace(b"</p>", b" zeppelin</p>")
    world.pipeline.run(ROWS)
    assert found(word) == 1
    assert world.catalog.texts().keys() == before.keys()
    hybrid = Retriever(world.embedder, world.store, world.catalog, top_k=5, mode="hybrid")
    assert hybrid.retrieve(word, "PGE")[0].stage == "hybrid"


class LongestFirst:
    def score(self, question: str, texts: list[str]) -> list[float]:
        return [float(len(text)) for text in texts]


def test_reranker_reorders_a_wider_pool_and_trims_it(world: World) -> None:
    world.pipeline.run(ROWS)
    plain = Retriever(world.embedder, world.store, world.catalog, top_k=5).retrieve("x", "PGE")
    ranked = Retriever(
        world.embedder, world.store, world.catalog, top_k=1, reranker=LongestFirst()
    ).retrieve("x", "PGE")
    assert [c.stage for c in ranked] == ["rerank"]
    assert ranked[0].score == max(len(f"{c.title}\n{c.text}") for c in plain)


def test_status_evidence_is_added_when_retrieval_missed_it(world: World) -> None:
    rows = [
        row.model_copy(update={"program_status": "closed", "status_as_of": date(2026, 1, 2)})
        for row in ROWS
    ]
    url = "https://example.org/loans"
    filler = b" plain words" * 60
    world.fetcher.pages[url] = world.fetcher.pages[url].replace(
        b"</p>", filler + b"</p><p>This program is closed.</p>"
    )
    world.pipeline.run(rows)
    retriever = Retriever(world.embedder, world.store, world.catalog, top_k=5)
    doc_id = next(r.doc_id for r in rows if r.url == url)
    all_chunks = retriever.retrieve("x", "PGE")
    without = [c for c in all_chunks if c.doc_id == doc_id and "is closed" not in c.text][:1]
    added = retriever.with_status_evidence(without)
    assert [c.stage for c in added[len(without) :]] == ["status"]
    assert "This program is closed." in added[-1].text
    assert retriever.with_status_evidence(added) == added


def found(world: World, question: str = "heat pump rebates loans") -> set[str]:
    retriever = Retriever(world.embedder, world.store, world.catalog, top_k=9, mode="hybrid")
    return {chunk.chunk_id for chunk in retriever.retrieve(question, "PGE")}


def test_a_failed_swap_leaves_the_old_version_answering(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.pipeline.run(ROWS)
    before, vectors = found(world), world.store.ids()

    def fail(*args: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(world.catalog, "replace", fail)
    # Same bytes, new metadata: the case where reusing ids would overwrite live vectors.
    changed = [ROWS[0].model_copy(update={"status_as_of": date(2026, 3, 1)}), *ROWS[1:]]
    run = world.pipeline.run(changed)
    assert run.failed == 1
    assert found(world) == before
    assert world.store.ids() == vectors  # the half-written vectors were cleared


def test_a_document_dropped_from_the_manifest_is_retired(world: World) -> None:
    world.pipeline.run(ROWS)
    without_loans = [row for row in ROWS if row.doc_id != "loans"]
    assert world.pipeline.run(without_loans, full=False).retired == 0
    preview = world.pipeline.run(without_loans, dry_run=True)
    assert preview.retired == 1 and "loans" in world.catalog.current_doc_ids()
    run = world.pipeline.run(without_loans)
    assert (run.retired, run.unchanged) == (1, 2)
    assert world.catalog.current("loans") is None
    assert not any(chunk_id.startswith("loans@") for chunk_id in world.store.ids() | found(world))
    assert world.pipeline.run(ROWS).changed == 1  # and it can come back
    assert world.catalog.current("loans").version == 2  # type: ignore[union-attr]


def test_marking_a_document_superseded_hides_it_without_embedding_again(world: World) -> None:
    world.pipeline.run(ROWS)
    embedded = len(world.embedder.embedded)
    newer = ROWS[1].model_copy(update={"superseded_by": "heat-pumps"})
    run = world.pipeline.run([ROWS[0], newer, ROWS[2]])
    assert (run.changed, run.unchanged) == (1, 2)
    assert not any(chunk_id.startswith("loans@") for chunk_id in found(world))
    assert len(world.embedder.embedded) == embedded


def test_only_a_full_run_that_read_something_counts_as_a_refresh(world: World) -> None:
    first = world.pipeline.run(ROWS)
    world.pipeline.run(ROWS[:1], full=False)
    world.fetcher.pages.clear()
    assert world.pipeline.run(ROWS).failed == 3
    assert world.catalog.last_refreshed() == first.finished_at
