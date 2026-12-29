import re

from rebate_rag.ingest.chunk import FixedSizeChunker
from rebate_rag.ingest.parse import Page


def spans(text: str) -> list[tuple[int, int]]:
    return [match.span() for match in re.finditer(r"\S+", text)]


def words(start: int, stop: int) -> str:
    return " ".join(f"w{n}" for n in range(start, stop))


def test_chunks_overlap_and_cover_everything() -> None:
    chunks = FixedSizeChunker(5, 2, spans).chunk([Page(number=None, text=words(0, 11))])
    assert [chunk.text for chunk in chunks] == [words(0, 5), words(3, 8), words(6, 11)]
    assert [chunk.token_count for chunk in chunks] == [5, 5, 5]


def test_page_range_and_heading_path() -> None:
    pages = [
        Page(number=1, text="# Rules\n## Income\none two"),
        Page(number=2, text="three four five"),
    ]
    chunks = FixedSizeChunker(50, 0, spans).chunk(pages)
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 2)
    later = FixedSizeChunker(4, 0, spans).chunk(pages)
    assert later[-1].heading_path == "Rules > Income"


def test_empty_document_has_no_chunks() -> None:
    assert FixedSizeChunker(5, 1, spans).chunk([Page(number=None, text="  ")]) == []
