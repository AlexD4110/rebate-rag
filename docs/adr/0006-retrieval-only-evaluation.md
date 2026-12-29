# 0006: Evaluate retrieval first, without a judge

Status: accepted

## Context
M3 asks for retrieval and answer scores. Answer scores need a paid model to write and grade
answers, which the owner has chosen to leave out for now.

## Decision
`rebate-rag eval` scores retrieval only: hit rate at 1, 3 and 5, MRR and retrieval time. A hit is
a chunk from a gold document that contains the gold evidence phrase, so the labels survive a
change of chunker.

## Deferred
- The LLM judge, faithfulness, correctness, refusal and citation validity, and the hand check of
  10 answers.
- The sealed test set (`eval/questions.test.jsonl`). The owner should write it, since the coding
  assistant may not open or edit it. It is needed before M4 picks a config.
- The spec asks for about 30 dev questions: there are 27 answerable and 3 unanswerable.
