import re

from rebate_rag.ingest.chunk import FixedSizeChunker, StructuredChunker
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


def test_structured_chunks_keep_tables_and_list_items_whole() -> None:
    table = "| size | limit |\n| 1 | a |\n| 2 | b |"
    text = f"# One\n{words(0, 8)}\n\n{table}\n\n- first item\n  continued here\n- second item"
    chunks = StructuredChunker(20, spans).chunk([Page(number=None, text=text)])
    assert all(chunk.token_count <= 20 for chunk in chunks)
    assert sum(table in chunk.text for chunk in chunks) == 1
    assert any("- first item\n  continued here" in chunk.text for chunk in chunks)


def test_structured_chunks_split_on_headings_and_merge_tiny_sections() -> None:
    text = f"# A\nx\n# B\n{words(0, 6)}\n# C\n{words(6, 12)}"
    chunks = StructuredChunker(20, spans).chunk([Page(number=1, text=text)])
    assert [chunk.heading_path for chunk in chunks] == ["A", "C"]
    assert chunks[0].text.startswith("# A") and "# B" in chunks[0].text


def test_structured_chunks_cut_only_an_oversized_block() -> None:
    chunks = StructuredChunker(5, spans).chunk([Page(number=None, text=words(0, 12))])
    assert [chunk.token_count for chunk in chunks] == [5, 5, 2]
