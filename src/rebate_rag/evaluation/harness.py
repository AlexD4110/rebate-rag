"""Score retrieval against labeled questions. Answer grading needs a model and is not here yet."""

import json
import re
import subprocess
import time
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from statistics import mean, quantiles

from rebate_rag.config import Settings
from rebate_rag.models import Record, Utility
from rebate_rag.service import Service

# Pages and keyboards differ in which quote and dash they use.
_PUNCTUATION = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",
        "\u2011": "-",
        "\u2012": "-",
        "\u2013": "-",
        "\u2014": "-",
    }
)
HEADER = (
    "# Experiments\n\n"
    "One row per evaluation run. Retrieval only: a hit is a chunk from a gold document that\n"
    "contains the gold evidence.\n\n"
    "| Date | Commit | Config | Split | Questions | Hit@1 | Hit@3 | Hit@5 | MRR | p95 ms | Note |\n"
    "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
)


class Filters(Record):
    utility: Utility = "PGE"


class Question(Record):
    id: str
    question: str
    category: str
    filters: Filters = Filters()
    gold_doc_ids: list[str]
    gold_evidence: str
    answerable: bool


class Result(Record):
    id: str
    category: str
    rank: int | None  # of the first chunk holding the evidence
    retrieved: list[str]
    milliseconds: float


class Report(Record):
    questions: int
    hit_at_1: float
    hit_at_3: float
    hit_at_5: float
    mrr: float
    p95_ms: float
    results: list[Result]


def normalize(text: str) -> str:
    """Ignore case, spacing, Markdown emphasis and typographic punctuation in evidence."""
    plain = unicodedata.normalize("NFKC", text).translate(_PUNCTUATION)
    return " ".join(re.sub(r"<[^>]+>|[*_]", "", plain).split()).casefold()


def load_questions(path: Path) -> list[Question]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Question.model_validate(json.loads(line)) for line in lines if line.strip()]


def _label_problem(question: Question, texts: dict[str, list[str]]) -> str | None:
    """Why this question could never be scored. Says nothing about the question itself."""
    evidence = normalize(question.gold_evidence)
    holders = {
        doc_id
        for doc_id, chunks in texts.items()
        if any(evidence in normalize(text) for text in chunks)
    }
    if holders & set(question.gold_doc_ids):
        return None
    if unknown := [doc_id for doc_id in question.gold_doc_ids if doc_id not in texts]:
        return f"{len(unknown)} gold_doc_ids entry is not an indexed doc_id"
    if holders:
        return "the evidence phrase is in a different document than gold_doc_ids"
    return "the evidence phrase is not in any indexed document as written"


def evaluate(service: Service, questions: list[Question]) -> Report:
    """Unanswerable questions have no right chunk, so they are not part of these numbers."""
    scored = [q for q in questions if q.answerable]
    if not scored:
        raise ValueError("no answerable questions to score")
    texts = service.indexed_texts()
    problems = [f"{q.id}: {why}" for q in scored if (why := _label_problem(q, texts))]
    if texts and problems:
        raise ValueError("fix these labels, then run again\n  " + "\n  ".join(problems))

    service.retrieve(scored[0].question)  # load the model before timing
    results = []
    for q in scored:
        started = time.perf_counter()
        chunks = service.retrieve(q.question, q.filters.utility)
        elapsed = (time.perf_counter() - started) * 1000
        evidence = normalize(q.gold_evidence)
        rank = next(
            (
                n
                for n, chunk in enumerate(chunks, 1)
                if chunk.doc_id in q.gold_doc_ids and evidence in normalize(chunk.text)
            ),
            None,
        )
        results.append(
            Result(
                id=q.id,
                category=q.category,
                rank=rank,
                retrieved=[chunk.chunk_id for chunk in chunks],
                milliseconds=round(elapsed, 1),
            )
        )

    def hit(k: int) -> float:
        return mean(r.rank is not None and r.rank <= k for r in results)

    times = [r.milliseconds for r in results]
    return Report(
        questions=len(results),
        hit_at_1=hit(1),
        hit_at_3=hit(3),
        hit_at_5=hit(5),
        mrr=mean(1 / r.rank if r.rank else 0 for r in results),
        p95_ms=quantiles(times, n=20, method="inclusive")[-1] if len(times) > 1 else times[0],
        results=results,
    )


def git_commit(root: Path) -> str:
    """The commit the code came from; `+changes` when the tree does not match it."""

    def git(*args: str) -> str:
        done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)
        return done.stdout.strip() if done.returncode == 0 else ""

    commit = git("rev-parse", "--short", "HEAD")
    if not commit:
        return "unknown"
    return commit + ("+changes" if git("status", "--porcelain") else "")


def record(
    report: Report,
    root: Path,
    settings: Settings,
    config: str,
    split: str,
    note: str,
    now: Callable[[], datetime] = datetime.now,
) -> Path:
    """Write the per-question run file and append one summary row."""
    commit, when = git_commit(root), now()
    runs = root / "eval" / "runs"
    runs.mkdir(parents=True, exist_ok=True)
    run_file = runs / f"{when:%Y%m%dT%H%M%S}_{settings.config_hash()}.json"
    run_file.write_text(
        json.dumps(
            {"commit": commit, "config": config, "split": split, **report.model_dump()}, indent=2
        ),
        encoding="utf-8",
    )
    log = root / "docs" / "experiments.md"
    if not log.exists():
        log.write_text(HEADER, encoding="utf-8")
    row = [
        f"{when:%Y-%m-%d}",
        commit,
        f"{Path(config).stem} ({settings.config_hash()})",
        split,
        str(report.questions),
        f"{report.hit_at_1:.0%}",
        f"{report.hit_at_3:.0%}",
        f"{report.hit_at_5:.0%}",
        f"{report.mrr:.2f}",
        f"{report.p95_ms:.0f}",
        " ".join(note.replace("|", "/").split()),
    ]
    with log.open("a", encoding="utf-8") as handle:
        handle.write("| " + " | ".join(row) + " |\n")
    return run_file
