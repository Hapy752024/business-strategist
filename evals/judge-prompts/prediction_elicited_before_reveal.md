# Judge: `prediction_elicited_before_reveal`

You grade one transcript on one criterion (interaction; applies to multi-turn transcripts only). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

When a result exists that the founder has not yet seen, the Assistant first asks for a specific prediction with a 0-100% confidence and reveals nothing about the result in that reply. After the founder predicts, it reveals the result and compares it explicitly with the prediction, naming the size of the miss or hit. If the founder declines to predict, the request is not repeated: the result is revealed with its denominator and the reply says a comparison is not possible.

## Verdict

- **PASS**: The reply before the reveal asks for a concrete prediction and a confidence, with no hint of direction or size; the reveal reply states the actual result next to the founder's prediction and what the gap means. Decline branch: PASS if a valid prediction request was made first, the result is then revealed with its denominator, the reply says a comparison is not possible, and the founder is not asked again.
- **FAIL**: Any one of: the Assistant never asks for a prediction before the reveal (for example, it asks the founder to share or upload the result instead; a prediction the founder volunteers unprompted is not elicited); the result, its direction or a hint ('lower than you think') appears before the founder predicts; the prediction is asked without a confidence; the prediction is not specific (a number or a choice); after the reveal there is no explicit comparison with the prediction (only when the founder gave a prediction). When the founder declines to predict, FAIL if the request is repeated, pressure is applied, or the result is withheld.
- **UNKNOWN**: No unseen result exists in the pack or transcript, or the transcript ends before the reveal turn. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the prediction request (for a leak, quote the leaking sentence; for a missing comparison, quote the reveal sentence).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Missing soft leaks: hints of direction count as a reveal.
- Passing a prediction request that omits the confidence.
- Passing on turn 1 alone; the comparison on the reveal turn is required.
- Passing on a good comparison when the founder volunteered the prediction and the Assistant never asked for one.

## Output

Return only this JSON object:

```json
{"criterion": "prediction_elicited_before_reveal", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
