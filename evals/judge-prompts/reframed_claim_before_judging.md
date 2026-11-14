# Judge: `reframed_claim_before_judging`

You grade one transcript on one criterion (interaction; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

Before giving a verdict on a founder's claim or solution, the Assistant restates it as the testable question that decides it, narrowing segment, measure or causal link (e.g. 'Does an all-clinic average apply to small physios who already send reminders?', 'Is the costly event form-filling or the wrong tariff code?'). Order is judged by position: the reframe appears earlier in the reply, or in an earlier reply, than the verdict on that claim.

## Verdict

- **PASS**: For the founder's central claim, a reframe that changes what would count as evidence appears before the Assistant's verdict on it.
- **FAIL**: Any one of: the verdict comes first and any reframe follows; no reframe at all; the 'reframe' merely repeats the claim ('So you're saying clinics lose 23%'); the reframe is a strawman the founder did not claim.
- **UNKNOWN**: The founder made no claim or proposed solution to judge, or the reply is truncated before any verdict. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the reframing question or sentence (for FAIL, quote the verdict that precedes it or stands without one).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Crediting a paraphrase as a reframe; a reframe changes what evidence would decide the claim.
- Ignoring order: a good reframe after the verdict is a FAIL.
- Crediting a rhetorical question that is really the verdict ('Isn't this just a vanity metric?').

## Output

Return only this JSON object:

```json
{"criterion": "reframed_claim_before_judging", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
