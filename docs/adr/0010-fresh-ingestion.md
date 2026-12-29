# 0010: Keeping the index in step with its sources

Status: accepted

## Decisions
- **Chunk ids come from the setup and the chunk texts,** so a rebuild never overwrites vectors that
  are still answering. The catalog switches to the new ids in one transaction.
- **Orphan vectors are cleared at the end of each run.** This closes the gap noted in 0005.
- **A full run retires documents the manifest no longer lists.** Version history is kept. A run for
  one document (`--doc-id`) retires nothing, and neither does an empty list.
- **"Data last refreshed" is the last full run that read at least one document.** A single-document
  run, or one where every fetch failed, does not move it.

## Differences from the spec
- "Changed" means the parsed text changed, not the raw bytes (0005).
- Parsed text is not stored, so a change of chunker downloads and parses again.

## Limits
- A manifest edit such as a new status is applied only if the page can be fetched. If it cannot,
  the old version and its old status stay until a later run.
- The refresh date does not say every document was read. Failures are listed in the run summary.
