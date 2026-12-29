# Experiments

One row per evaluation run. Retrieval only: a hit is a chunk from a gold document that
contains the gold evidence.

| Date | Commit | Config | Split | Questions | Hit@1 | Hit@3 | Hit@5 | MRR | p95 ms | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 | 0c78e6d+changes | default (cd8d7a006a9d) | dev | 27 | 67% | 89% | 93% | 0.78 | 9 | baseline: fixed chunks, vector only |
| 2026-12-29 | 130a7ed+changes | default (118d3631fd36) | dev | 27 | 67% | 89% | 93% | 0.78 | 9 | removed status from two multi-program pages |
