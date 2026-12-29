# 0003: Local embedding model

Status: accepted (the specific model is still open)

## Context
Chunking and retrieval experiments re-embed the corpus many times.

## Decision
Use a small open model through sentence-transformers, behind an `Embedder` protocol. The model
name lives in config, and mixing models in one index is refused.

## Alternatives
- Hosted embedding API: possibly better quality, but costs money on each re-index, needs a
  second key, and the model can change outside our control.

## Consequences
Free and offline after the first download. sentence-transformers pulls in PyTorch, which makes
installs large and affects the "working demo in 10 minutes" goal. Compare two models on the dev
set in M4.
