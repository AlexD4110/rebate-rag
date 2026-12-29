"""Command-line entry point. Commands arrive with their milestones."""

from pathlib import Path
from typing import Annotated

import typer

from rebate_rag import __version__
from rebate_rag.config import load_settings
from rebate_rag.evaluation.harness import evaluate, load_questions, record
from rebate_rag.generate.llm import LLMError
from rebate_rag.service import AskRequest, IndexNotBuiltError, UnknownDocumentError, build_service

app = typer.Typer(help="Energy efficiency program finder for PG&E homeowners.")


def _print_version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit


@app.callback(invoke_without_command=True, no_args_is_help=True)
def main(
    version: Annotated[
        bool,
        typer.Option("--version", callback=_print_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    """Find programs and ask questions about them."""


@app.command()
def validate() -> None:
    """Check programs.json and sources.yaml. Run from the repository root."""
    build_service(Path.cwd())
    typer.echo("programs.json and sources.yaml are valid")


@app.command()
def ingest(
    doc_id: Annotated[str | None, typer.Option(help="Only this document.")] = None,
    force: Annotated[bool, typer.Option(help="Re-process even if unchanged.")] = False,
    dry_run: Annotated[bool, typer.Option(help="Report what would change.")] = False,
    config: Annotated[str, typer.Option(help="Settings file.")] = "config/default.yaml",
) -> None:
    """Fetch, parse, chunk and embed the sources in the manifest."""
    try:
        run = build_service(Path.cwd(), config).ingest(doc_id, force=force, dry_run=dry_run)
    except (UnknownDocumentError, ValueError) as error:
        typer.echo(f"Cannot ingest: {error}", err=True)
        raise typer.Exit(2) from error
    for name in (
        "fetched",
        "unchanged",
        "changed",
        "failed",
        "chunks_added",
        "chunks_removed",
        "retired",
    ):
        typer.echo(f"{name.replace('_', ' '):<16}{getattr(run, name):>6}")
    for problem in run.errors:
        typer.echo(problem, err=True)
    if run.failed:
        raise typer.Exit(1)


@app.command()
def ask(
    question: str,
    utility: Annotated[str, typer.Option(help="PGE or OTHER.")] = "PGE",
) -> None:
    """Answer a question from the ingested documents, with citations."""
    try:
        request = AskRequest.model_validate({"question": question, "utility": utility})
        answer = build_service(Path.cwd()).ask(request)
    except (IndexNotBuiltError, LLMError, ValueError) as error:
        typer.echo(f"Cannot answer: {error}", err=True)
        raise typer.Exit(1) from error
    for notice in answer.notices:
        typer.echo(f"STATUS: {notice}")
    typer.echo(answer.answer)
    for c in answer.citations:
        page = f", page {c.page}" if c.page else ""
        typer.echo(f"\n[{c.n}] {c.title}{page}\n    {c.publisher}. {c.date_text}\n    {c.url}")
    if not answer.answerable:
        typer.echo(f"\nOfficial program page: {answer.official_url}")


@app.command("eval")
def run_eval(
    split: Annotated[str, typer.Option(help="dev or test.")] = "dev",
    config: Annotated[str, typer.Option(help="Settings file.")] = "config/default.yaml",
    note: Annotated[str, typer.Option(help="One line for the experiments log.")] = "",
) -> None:
    """Score retrieval on labeled questions and log the run."""
    root = Path.cwd()
    if split not in ("dev", "test"):
        typer.echo("--split must be dev or test", err=True)
        raise typer.Exit(2)
    try:
        questions = load_questions(root / "eval" / f"questions.{split}.jsonl")
        report = evaluate(build_service(root, config), questions)
    except (OSError, ValueError, IndexNotBuiltError) as error:
        typer.echo(f"Cannot evaluate: {error}", err=True)
        raise typer.Exit(1) from error
    run_file = record(report, root, load_settings(root / config), config, split, note)
    typer.echo(f"{report.questions} questions")
    for label, value in (
        ("hit@1", report.hit_at_1),
        ("hit@3", report.hit_at_3),
        ("hit@5", report.hit_at_5),
    ):
        typer.echo(f"{label:<8}{value:.0%}")
    typer.echo(f"{'MRR':<8}{report.mrr:.2f}")
    typer.echo(f"{'p95':<8}{report.p95_ms:.0f} ms")
    for result in report.results:
        if result.rank is None:
            typer.echo(f"missed  {result.id} ({result.category})")
    typer.echo(f"details: {run_file.relative_to(root)}")
