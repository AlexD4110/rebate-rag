# 0008: Hybrid retrieval over fixed chunks, chosen on the dev set

Status: provisional, until the sealed test set confirms it

## Results on 27 dev questions (December 29, 2026)
| Setup | Hit@1 | Hit@3 | Hit@5 | MRR |
| --- | --- | --- | --- | --- |
| Fixed chunks, vector (baseline) | 67% | 89% | 93% | 0.78 |
| Structured chunks, vector | 78% | 89% | 93% | 0.84 |
| Fixed chunks, hybrid | 85% | 96% | 96% | 0.91 |
| Structured chunks, hybrid | 74% | 89% | 93% | 0.82 |

## Decision
Use fixed chunks with vector and keyword search joined by reciprocal rank fusion.

## Caveats
- One question is 3.7 points, so only the hit@1 and MRR gaps are more than a question or two.
- The questions were written from the indexed text and share its words, which favours keyword
  search. Real questions may gain less.
- The two changes did not add up: structured chunks helped vector search and hurt hybrid.
- "Can I still get a HEEHRA rebate?" is still missed by every setup. The status notice added in
  code covers it for now.

## Not done
The cross-encoder reranker (needs its model downloaded), and the single run on the test set.
