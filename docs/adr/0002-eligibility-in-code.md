# 0002: Eligibility is computed in code, not by RAG

Status: accepted

## Context
Income limits and program status decide whether a household is told it qualifies. A wrong
answer costs the homeowner time or money.

## Decision
Eligibility is pure Python over curated records in `data/programs/programs.json`. No LLM takes
part. Each rule cites the source document that proves it.

## Alternatives
- Let the LLM decide from retrieved text: not deterministic, hard to test at boundaries, and
  exposed to badly parsed tables.
- Extract rules with an LLM at ingest time: may help curation later, but a person must review.

## Consequences
Every boundary can be unit tested. Program facts are curated by hand and go stale unless
reviewed; every result shows `status_as_of`.
