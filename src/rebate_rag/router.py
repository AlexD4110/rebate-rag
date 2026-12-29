"""One rule in front of RAG: it must never decide whether someone qualifies."""

import re

_OWN_ELIGIBILITY = re.compile(
    r"\b(am i eligible|do i qualify|can i qualify|am i qualified)\b", re.IGNORECASE
)


def asks_about_own_eligibility(question: str) -> bool:
    return bool(_OWN_ELIGIBILITY.search(question))
