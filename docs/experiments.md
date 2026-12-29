# Experiments

One row per evaluation run. Retrieval only: a hit is a chunk from a gold document that
contains the gold evidence.

## Notes
- **Recorded test result: 7 of 9** (hit rate at 5 of 78%), run once on December 29, 2026.
- t006 had a narrow label: the top results gave the right amount in other words. Corrected, it
  would be 8 of 9. The label was not changed and the test was not rerun.
- The dev set grew from 27 to 32 answerable questions on December 29, 2026 (five status
  questions). Rows with different question counts are not comparable.
- Rejected: giving short availability notices their own chunk (147 to 170 chunks, same source
  text). It scored worse on status and other questions alike. The code was removed, so that row
  cannot be rerun.

## Runs
| Date | Commit | Config | Split | Questions | Hit@1 | Hit@3 | Hit@5 | MRR | p95 ms | Note |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-29 | 0c78e6d+changes | default (cd8d7a006a9d) | dev | 27 | 67% | 89% | 93% | 0.78 | 9 | baseline: fixed chunks, vector only |
| 2026-12-29 | 130a7ed+changes | default (118d3631fd36) | dev | 27 | 67% | 89% | 93% | 0.78 | 9 | removed status from two multi-program pages |
| 2026-12-29 | 6d88b06+changes | structured (72f0c9029817) | dev | 27 | 78% | 89% | 93% | 0.84 | 9 | structure-aware chunks, vector only |
| 2026-12-29 | 6d88b06+changes | hybrid (78cf7d1c8462) | dev | 27 | 85% | 96% | 96% | 0.91 | 10 | keyword plus vector with RRF, fixed chunks |
| 2026-12-29 | 6d88b06+changes | structured-hybrid (b13bdaef9957) | dev | 27 | 74% | 89% | 93% | 0.82 | 10 | structured chunks plus keyword and vector |
| 2026-12-29 | 6d88b06+changes | default (6dff6d0bcbb3) | dev | 27 | 67% | 89% | 93% | 0.78 | 9 | baseline rerun after M4 code |
| 2026-12-29 | 6d88b06+changes | baseline (6dff6d0bcbb3) | dev | 27 | 67% | 89% | 93% | 0.78 | 10 | recheck with pinned experiment config |
| 2026-12-29 | 6d88b06+changes | structured (7b954c29efad) | dev | 27 | 78% | 89% | 93% | 0.84 | 9 | recheck with pinned experiment config |
| 2026-12-29 | 6d88b06+changes | hybrid (78cf7d1c8462) | dev | 27 | 85% | 96% | 96% | 0.91 | 9 | recheck with pinned experiment config |
| 2026-12-29 | 61cacde+changes | hybrid-rerank (5293acd837a0) | dev | 27 | 81% | 89% | 96% | 0.87 | 113 | hybrid plus cross-encoder rerank |
| 2026-12-29 | 61cacde+changes | vector-rerank (26bcf7f51ee6) | dev | 27 | 81% | 89% | 96% | 0.87 | 111 | vector plus cross-encoder rerank |
| 2026-12-29 | 61cacde+changes | default (b6f90eb3d874) | dev | 27 | 85% | 96% | 96% | 0.91 | 10 | default (hybrid, rerank off) |
| 2026-12-29 | 0f85eb5+changes | default (b6f90eb3d874) | test | 9 | 67% | 78% | 78% | 0.70 | 11 | final M4 setup |
| 2026-12-29 | fb7c6b0+changes | default (b6f90eb3d874) | dev | 32 | 72% | 88% | 91% | 0.80 | 10 | new baseline: dev set now 32 answerable (5 status questions added) |
| 2026-12-29 | fb7c6b0+changes | status-notices (ae2d6b05be90) | dev | 32 | 59% | 81% | 84% | 0.71 | 10 | status notices in their own chunk (vs 32-question baseline) |
| 2026-12-29 | fb7c6b0+changes | default (b6f90eb3d874) | dev | 32 | 72% | 88% | 91% | 0.80 | 9 | confirm: status-notice change removed, same as the 32-question baseline |
