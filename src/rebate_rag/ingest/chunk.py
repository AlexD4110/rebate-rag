"""Split parsed pages into chunks. M2 has the fixed-size baseline only."""

import re
from collections.abc import Callable
from typing import Protocol

from rebate_rag.ingest.parse import Page
from rebate_rag.models import Record

Tokenize = Callable[[str], list[tuple[int, int]]]
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)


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
        text, starts = "", []
        for page in pages:
            starts.append((len(text), page.number))
            text += page.text + "\n\n"
        spans = self._tokenize(text)
        headings = [(m.start(), len(m[1]), m[2]) for m in _HEADING.finditer(text)]
        chunks = []
        for first in range(0, len(spans), self._size - self._overlap):
            window = spans[first : first + self._size]
            begin, end = window[0][0], window[-1][1]
            chunks.append(
                TextChunk(
                    text=text[begin:end],
                    heading_path=_heading_path(headings, begin),
                    page_start=_page_at(starts, begin),
                    page_end=_page_at(starts, end - 1),
                    token_count=len(window),
                )
            )
            if first + self._size >= len(spans):
                break
        return chunks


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
