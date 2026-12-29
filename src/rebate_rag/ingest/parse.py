"""PDF to Markdown pages, HTML to main text."""

import pymupdf
import pymupdf4llm  # type: ignore[import-untyped]
import trafilatura

from rebate_rag.models import Record


class ParseError(Exception):
    """A document holds no text we can read."""


class Page(Record):
    number: int | None  # None for web pages
    text: str


def parse(content: bytes) -> list[Page]:
    pages = _parse_pdf(content) if content.startswith(b"%PDF") else _parse_html(content)
    if not any(page.text.strip() for page in pages):
        raise ParseError("no readable text")
    return pages


def _parse_pdf(content: bytes) -> list[Page]:
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:  # type: ignore[no-untyped-call]
            chunks = pymupdf4llm.to_markdown(document, page_chunks=True, show_progress=False)
    except (RuntimeError, ValueError) as error:
        raise ParseError(f"unreadable PDF: {error}") from error
    return [Page(number=number, text=chunk["text"]) for number, chunk in enumerate(chunks, 1)]


def _parse_html(content: bytes) -> list[Page]:
    text = trafilatura.extract(
        content, output_format="markdown", include_tables=True, favor_recall=True
    )
    return [Page(number=None, text=text or "")]
