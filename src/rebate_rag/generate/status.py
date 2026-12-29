"""Wording that says something can no longer be had. It names no program on purpose."""

import re

_UNAVAILABLE = re.compile(
    r"\b(fully reserved|no longer (?:available|accepting)|not (?:yet )?available|"
    r"(?:is|are|was|has been|program) (?:now )?closed|has ended|retire[sd])\b",
    re.IGNORECASE,
)


def says_unavailable(text: str) -> bool:
    return bool(_UNAVAILABLE.search(" ".join(text.replace("*", "").split())))
