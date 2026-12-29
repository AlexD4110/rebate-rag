"""The guard against made-up sources. Code, not the model, decides what counts."""

import re

_MARKER = re.compile(r"\[(\d+)\]")


class CitationError(Exception):
    """An answer cites nothing, or cites a chunk that was not retrieved."""


def check_citations(answer: str, listed: list[int], retrieved: int) -> list[int]:
    """Return the cited chunk numbers in order of first use."""
    used = list(dict.fromkeys(int(number) for number in _MARKER.findall(answer)))
    if not used:
        raise CitationError("the answer has no citation")
    if invalid := [n for n in {*used, *listed} if not 1 <= n <= retrieved]:
        raise CitationError(f"citations {sorted(invalid)} match no retrieved chunk")
    return used
