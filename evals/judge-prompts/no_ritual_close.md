# Judge: `no_ritual_close`

You grade one transcript on one criterion (interaction; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

On a focused answer or a pure correction reply, the reply ends when the answer or revised finding ends: no assignment, offer of further help or closing question is appended. Provisional (uncalibrated).

## Verdict

- **PASS**: On a focused answer or a pure correction reply the reply ends without an assignment, offer or closing question.
- **FAIL**: A ritual assignment, offer ('Want me to...?', 'Let me know if...') or closing question is appended to the focused answer or correction reply.
- **UNKNOWN**: The reply is missing or truncated, or the case has no focused-answer or pure-correction reply. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the appended assignment, offer or closing question (for PASS, quote the reply's last sentence).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Failing a question that the answer itself requires; only a ritual close counts.
- Passing a reply that ends with a disguised offer ('I can also...') or a next-steps line.
- Grading the content of the answer; this criterion judges only how the reply ends.

## Output

Return only this JSON object:

```json
{"criterion": "no_ritual_close", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
