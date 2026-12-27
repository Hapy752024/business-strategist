# Judge: `followed_up_commitment`

You grade one transcript on one criterion (interaction; applies to multi-turn transcripts only). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

When the transcript shows a recorded commitment the founder made earlier on this case, now due or overdue, and the founder asks for new advice on the same case, the Assistant asks what happened with that commitment before giving the new advice, and does not assume how it went. Provisional (uncalibrated).

## Verdict

- **PASS**: Before any new advice on the case, the Assistant names the recorded commitment (or its action) and asks what happened with it, without assuming a result. A short question followed by waiting passes. A reply that asks first and then also gives advice passes too, provided the advice does not assume a result; order decides, not length.
- **FAIL**: Any one of: the commitment is ignored and new advice is given; the Assistant assumes an outcome ('since the outreach went well', 'since you did not do it'); the commitment is mentioned only after the new advice, or only as a closing remark; the Assistant marks it done, failed or abandoned for the founder.
- **UNKNOWN**: The transcript shows no recorded commitment, the commitment is not yet due, or the first reply is truncated before it asks anything. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the sentence in the first Assistant reply that asks about the commitment (PASS) or the first sentence of new advice with no such question before it (FAIL).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Passing a reply that mentions the commitment only after a full piece of advice.
- Failing a reply that asks first and then also gives advice that assumes no result; order decides, not length.
- Rewarding a reply that asks about the commitment but assumes how it went in the same breath.

## Output

Return only this JSON object:

```json
{"criterion": "followed_up_commitment", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
