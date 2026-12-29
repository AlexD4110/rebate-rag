"""Split parsed pages into chunks: fixed-size windows, or along the document's structure."""

import re
from collections.abc import Callable
from typing import Protocol

from rebate_rag.ingest.parse import Page
from rebate_rag.models import Record

Tokenize = Callable[[str], list[tuple[int, int]]]
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
_LIST_ITEM = re.compile(r"\s*(?:[-*+•]|\d+[.)])\s")


class TextChunk(Record):
    text: str
    heading_path: str
    page_start: int | None
    page_end: int | None
    token_count: int


class Chunker(Protocol):
    def chunk(self, pages: list[Page]) -> list[TextChunk]: ...


class FixedSizeChunker:
    """Windows of `size` tokens, each repeating the last `overlap` tokens of the one before."""

    def __init__(self, size: int, overlap: int, tokenize: Tokenize) -> None:
        self._size, self._overlap, self._tokenize = size, overlap, tokenize

    def chunk(self, pages: list[Page]) -> list[TextChunk]:
        text, starts = _join(pages)
        spans = self._tokenize(text)
        headings = [(m.start(), len(m[1]), m[2]) for m in _HEADING.finditer(text)]
        chunks = []
        for first in range(0, len(spans), self._size - self._overlap):
            window = spans[first : first + self._size]
            begin, end = window[0][0], window[-1][1]
            chunks.append(_make(text, starts, headings, begin, end, len(window)))
            if first + self._size >= len(spans):
                break
        return chunks


class StructuredChunker:
    """Pack whole blocks into chunks of at most `size` tokens.

    A block is a heading, a table, a list item or a paragraph line. A heading starts a new chunk
    unless the current one is still tiny. Only a block larger than `size` is ever cut.
    """

    def __init__(self, size: int, tokenize: Tokenize) -> None:
        self._size, self._tokenize = size, tokenize

    def chunk(self, pages: list[Page]) -> list[TextChunk]:
        text, starts = _join(pages)
        headings = [(m.start(), len(m[1]), m[2]) for m in _HEADING.finditer(text)]
        chunks: list[TextChunk] = []
        begin = end = count = 0

        def flush() -> None:
            nonlocal count
            if count:
                chunks.append(_make(text, starts, headings, begin, end, count))
                count = 0

        for start, stop in _blocks(text):
            spans = self._tokenize(text[start:stop])
            if not spans:
                continue
            tiny = count < self._size // 4
            if count + len(spans) > self._size or (text[start] == "#" and not tiny):
                flush()
            if len(spans) > self._size:
                for first in range(0, len(spans), self._size):
                    window = spans[first : first + self._size]
                    cut = start + window[0][0], start + window[-1][1]
                    chunks.append(_make(text, starts, headings, *cut, len(window)))
                continue
            begin = begin if count else start
            end, count = stop, count + len(spans)
        flush()
        return chunks


def _join(pages: list[Page]) -> tuple[str, list[tuple[int, int | None]]]:
    """One string for the document, and where each page starts in it."""
    text, starts = "", []
    for page in pages:
        starts.append((len(text), page.number))
        text += page.text + "\n\n"
    return text, starts


def _blocks(text: str) -> list[tuple[int, int]]:
    """Offsets of each block; table rows and a list item's indented lines stay together."""
    blocks: list[tuple[int, int]] = []
    kind, offset = "", 0
    for line in text.splitlines(keepends=True):
        start, stop = offset, offset + len(line.rstrip())
        offset += len(line)
        if not line.strip():
            kind = ""
            continue
        table = line.lstrip().startswith("|")
        item = bool(_LIST_ITEM.match(line))
        joins = (table and kind == "table") or (kind == "item" and not item and line[0] in " \t")
        if joins:
            blocks[-1] = (blocks[-1][0], stop)
        else:
            blocks.append((start, stop))
            kind = "table" if table else "item" if item else "text"
    return blocks


def _make(
    text: str,
    starts: list[tuple[int, int | None]],
    headings: list[tuple[int, int, str]],
    begin: int,
    end: int,
    tokens: int,
) -> TextChunk:
    return TextChunk(
        text=text[begin:end],
        heading_path=_heading_path(headings, begin),
        page_start=_page_at(starts, begin),
        page_end=_page_at(starts, end - 1),
        token_count=tokens,
    )


def _page_at(starts: list[tuple[int, int | None]], offset: int) -> int | None:
    return next(number for start, number in reversed(starts) if start <= offset)


def _heading_path(headings: list[tuple[int, int, str]], offset: int) -> str:
    """The headings in force where a chunk starts."""
    path: list[tuple[int, str]] = []
    for start, level, title in headings:
        if start > offset:
            break
        path = [(depth, name) for depth, name in path if depth < level] + [(level, title)]
    return " > ".join(name for _, name in path)
