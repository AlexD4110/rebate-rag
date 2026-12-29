# 0005: Ingestion choices for the baseline

Status: accepted

## Decisions
- **Change detection compares the parsed text.** The raw bytes are still hashed and recorded, but
  several sites change tokens on every request: 9 of 22 documents looked changed on an immediate
  rerun. Only new text makes a new version.
- **Vectors are written before the catalog switches over.** The catalog decides what exists, so a
  failure part way leaves the old version answering. M5 still needs to clean up orphan vectors.
- **Chunks are 450 tokens of the embedding model,** not the spec's example of 500, because the
  model reads at most 512 including the title and headings.
- **No `temperature`.** The configured model rejects it; `llm_effort` is set instead.

## Known weaknesses, to measure in M3
- A chunk that lists amounts may not contain the sentence saying funds are reserved. The answer
  relies on the status label from the manifest.
- Some pages bring form error messages and menus into their chunks.
- `pge-guide-techclean` yields no text: the page is drawn by JavaScript.

## Licensing
PyMuPDF and pymupdf4llm are AGPL-3.0 (or commercial). This matters for the open choice of a
license for this repository: publishing it under MIT alone would not cover these dependencies.
