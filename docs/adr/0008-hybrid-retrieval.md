# 0008: Hybrid retrieval over fixed chunks, chosen on the dev set

Status: accepted, with the test set below the spec target

## Results on 27 dev questions (December 29, 2026)
| Setup | Hit@1 | Hit@3 | Hit@5 | MRR |
| --- | --- | --- | --- | --- |
| Fixed chunks, vector (baseline) | 67% | 89% | 93% | 0.78 |
| Structured chunks, vector | 78% | 89% | 93% | 0.84 |
| Fixed chunks, hybrid | 85% | 96% | 96% | 0.91 |
| Structured chunks, hybrid | 74% | 89% | 93% | 0.82 |
| Fixed chunks, vector, rerank | 81% | 89% | 96% | 0.87 |
| Fixed chunks, hybrid, rerank | 81% | 89% | 96% | 0.87 |

## Decision
Use fixed chunks with vector and keyword search joined by reciprocal rank fusion.

## Caveats
- One question is 3.7 points, so only the hit@1 and MRR gaps are more than a question or two.
- The questions were written from the indexed text and share its words, which favours keyword
  search. Real questions may gain less.
- The two changes did not add up: structured chunks helped vector search and hurt hybrid.
- "Can I still get a HEEHRA rebate?" is still missed by every setup. The status notice added in
  code covers it for now.

## Reranker
`cross-encoder/ms-marco-MiniLM-L-6-v2` improved on plain vector search but did not beat hybrid
search, and took retrieval from about 10 ms to about 110 ms (p95). It stays off (`rerank: false`).
Other reranker models were not compared.

## Test set (run once, December 29, 2026)
The owner wrote the questions. 9 are answerable and were scored.

| Setup | Hit@1 | Hit@3 | Hit@5 | MRR |
| --- | --- | --- | --- | --- |
| Fixed chunks, hybrid | 67% | 78% | 78% | 0.70 |

- Hit@5 is 7 of 9, below the spec's 85% target. One question is 11 points.
- It is well below the dev set (96%), as expected for questions not written from the indexed text.
- Missed: t005 (stale_status) and t006 (exact_terms).
- The setup was not changed in response. Further tuning uses the dev set only; these questions
  are no longer a fresh check once their misses guide a change.
