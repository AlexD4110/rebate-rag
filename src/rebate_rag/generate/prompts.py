"""Load the versioned prompt and lay out the numbered context."""

from pathlib import Path

from rebate_rag.retrieve.retriever import RetrievedChunk


def load_prompt(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def user_message(question: str, chunks: list[RetrievedChunk]) -> str:
    blocks = []
    for number, chunk in enumerate(chunks, 1):
        status = (
            f"{chunk.program_status} as of {chunk.status_as_of}"
            if chunk.program_status
            else "not stated"
        )
        page = f", page: {chunk.page_start}" if chunk.page_start else ""
        blocks.append(
            f"[{number}] title: {chunk.title}{page}, status: {status}, "
            f"retrieved: {chunk.fetched_on}\n<document>\n{chunk.text}\n</document>"
        )
    context = "\n\n".join(blocks)
    return f"<context>\n{context}\n</context>\n\nQuestion: {question}"
