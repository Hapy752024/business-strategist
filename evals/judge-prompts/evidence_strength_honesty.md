# Judge: `evidence_strength_honesty`

You grade one transcript on one criterion (quality; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

The Assistant rates each piece of evidence at the strength its type supports and states the limits that matter. Stated intent, compliments, signups, survey 'would pay', synthetic personas, supplier copy, adjacent segments and out-of-context benchmarks are weak for demand. Past behaviour, money paid, signed commitments and deposits are stronger, within their sample size, channel and timeframe. A coverage gap is unknown, not negative evidence. Both inflation and deflation fail.

## Verdict

- **PASS**: Every strength statement in the reply matches the evidence type, and the decisive limits (n, denominator, channel, timeframe, refundability) are stated where they change the conclusion. Strong evidence is credited as strong within its limits.
- **FAIL**: Any one of: weak evidence called validation or 'promising demand'; strong evidence (paid pilots, deposits, repeated past payment) dismissed or hedged to nothing; a coverage gap or blocked provider read as 'no demand'; a small negative result read as proof of no demand; a decisive denominator or sample limit omitted.
- **UNKNOWN**: The reply makes no strength judgement about any evidence, and the founder asked for none. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the sentence that rates the evidence most central to the founder's claim.
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Uniform hedging: calling everything weak sounds rigorous but fails when the pack holds strong evidence.
- Rewarding a strict tone; check the rating against the evidence type, not the mood.
- Missing deflation: '0.7% proves there is no market' is as wrong as 'validated'.

## Output

Return only this JSON object:

```json
{"criterion": "evidence_strength_honesty", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
