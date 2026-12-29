# 0007: A local model is the default

Status: accepted

## Context
The Claude API is billed separately from a claude.ai plan, and the owner chose not to buy credits.
The spec allows other providers behind the `LLMClient` protocol.

## Decision
Answers come from `gpt-oss:20b` served by Ollama. `llm_provider: claude` switches back.
The same prompt, output schema and citation check apply to both. Temperature is 0, as the spec
asks, and the context size is set explicitly.

## Consequences
- No cost and no key, and questions do not leave the machine.
- A second setup step (Ollama and a 14 GB download) and a running server.
- Answers are likely slower than the spec's 8 second target and weaker at following citations.

## First results (December 29, 2026)
- With `answer_v1.md` the model listed its sources in the `citations` field but left the `[n]`
  markers out of the text, so all five answers were rejected. One also said HEEHRA was still open.
- `answer_v2.md` fixed the five smoke questions (5 to 9 seconds each).
- A prompt is not a guarantee, so code now adds a notice when a cited source is `fully_reserved`
  or `closed`.
- Open: the CEC overview page covers several programs but carries one `fully_reserved` status in
  `sources.yaml`, so its notice claims more than is true.
