from datetime import datetime
from pathlib import Path

import pytest

from rebate_rag.config import load_settings
from rebate_rag.evaluation.harness import Question, evaluate, load_questions, normalize, record
from rebate_rag.retrieve.retriever import RetrievedChunk

ROOT = Path(__file__).parents[2]


def chunk(doc_id: str, text: str) -> RetrievedChunk:
    return RetrievedChunk.model_construct(chunk_id=f"{doc_id}#0", doc_id=doc_id, text=text)


class FakeService:
    """Always returns the same ranking: a distractor, then the chunk with the evidence."""

    def __init__(self) -> None:
        self.ranking = [
            chunk("other", "Rebates are fully reserved"),
            chunk("gold", "Rebates are **fully**\n reserved"),
        ]

    def indexed_texts(self) -> dict[str, list[str]]:
        return {c.doc_id: [c.text] for c in self.ranking}

    def retrieve(self, question: str, utility: str = "PGE") -> list[RetrievedChunk]:
        return self.ranking


def question(number: int, evidence: str, answerable: bool = True) -> Question:
    return Question(
        id=f"q{number}",
        question="Is it open?",
        category="stale_status",
        gold_doc_ids=["gold"],
        gold_evidence=evidence,
        answerable=answerable,
    )


def test_rank_counts_only_gold_documents_and_ignores_formatting() -> None:
    questions = [question(1, "fully reserved"), question(2, "", answerable=False)]
    report = evaluate(FakeService(), questions)  # type: ignore[arg-type]
    assert (report.questions, report.hit_at_1, report.hit_at_3, report.mrr) == (1, 0, 1, 0.5)


def test_evidence_missing_from_the_index_is_an_error() -> None:
    with pytest.raises(ValueError, match="q1"):
        evaluate(FakeService(), [question(1, "no such words")])  # type: ignore[arg-type]


def test_each_run_adds_one_row_and_a_run_file(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    report = evaluate(FakeService(), [question(1, "fully reserved")])  # type: ignore[arg-type]
    settings = load_settings(ROOT / "config/default.yaml")
    for second in (1, 2):
        record(
            report,
            tmp_path,
            settings,
            "config/default.yaml",
            "dev",
            "a | note",
            now=lambda at=datetime(2026, 12, 29, 1, 2, second): at,
        )
    rows = (tmp_path / "docs/experiments.md").read_text().splitlines()
    assert sum(line.startswith("| 2026-12-29") for line in rows) == 2
    assert rows[-1].endswith("| a / note |")
    assert len(list((tmp_path / "eval/runs").iterdir())) == 2


def test_dev_questions_are_well_formed() -> None:
    questions = load_questions(ROOT / "eval/questions.dev.jsonl")
    assert len({q.id for q in questions}) == len(questions) >= 30
    assert all(bool(q.gold_evidence) == q.answerable == bool(q.gold_doc_ids) for q in questions)


def test_evidence_matches_across_typographic_punctuation() -> None:
    assert normalize("PG\u2019s 30\u201335%\u00a0discount") == normalize("pg's 30-35% discount")
