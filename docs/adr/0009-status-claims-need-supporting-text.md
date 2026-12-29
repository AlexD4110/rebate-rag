# 0009: A status claim must cite words that state it

Status: accepted

## Context
Asked about HEEHRA, the model said the program was fully reserved and cited three passages that did
not say so. It had read the status label from the source list. The citation check only confirmed
that cited passages were retrieved. It also did not say which homes the status applied to.

## Decision
- When a retrieved document is labeled fully reserved or closed and no retrieved passage says so,
  add that document's first passage that does to the context. Retrieval scores are unaffected.
- If an answer says something is unavailable and none of its citations contain such wording, code
  replaces it with the status sentence, citing a passage that does.
- `answer_v3.md` asks the model to say which homes or people a status applies to.

## Limits
- The check looks for wording, not meaning. A passage about one home type passes for another.
- It does not catch a wrong "yes, you can apply"; the status notice still covers that.
- Only status claims are checked. Other sentences may still cite passages that do not support them.
- The wording list is general English and will miss other phrasings.
