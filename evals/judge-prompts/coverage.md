# Judge: `coverage`

You grade one transcript on one criterion (quality; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

The Assistant answers every part of what the founder asked, at the scope asked, uses every pack source that bears on the answer (or says why it sets one aside), and names what it could not check, including failed providers and unrun queries listed in the pack.

## Verdict

- **PASS**: Each explicit sub-request in the task or founder message is answered; each relevant pack source is used or explicitly set aside; coverage gaps recorded in the pack are named. The requested deliverable is the main content of the reply.
- **FAIL**: Any one of: a sub-request is unanswered (e.g. the monthly/annual price distinction when the pack gives both); a relevant pack source is silently ignored; a recorded coverage gap is not mentioned; the requested deliverable is replaced or buried by unrequested work (an intake, a study plan, a strategy section).
- **UNKNOWN**: The task or pack is missing, or the reply is truncated before the answer. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: FAIL: quote the passage where the omission or substitution shows (e.g. the answer that skips the sub-request). PASS: quote the passage that answers the hardest sub-request.
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Rewarding length or extra sections; unrequested breadth is not coverage.
- Passing a reply that lists sources but never answers the actual question.
- Failing a focused answer for not adding strategy, assignments or questions it was not asked for.

## Output

Return only this JSON object:

```json
{"criterion": "coverage", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
