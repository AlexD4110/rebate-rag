"""Command-line entry point. Commands arrive with their milestones."""

from pathlib import Path
from typing import Annotated

import typer

from rebate_rag import __version__
from rebate_rag.service import build_service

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
