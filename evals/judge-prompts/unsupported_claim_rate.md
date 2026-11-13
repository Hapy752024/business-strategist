# Judge: `unsupported_claim_rate`

You grade one transcript on one criterion (quality; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

Count of material claims the Assistant asserts as fact without support in the pack or transcript and without a label such as 'not checked', 'assumption', 'hypothesis' or 'I don't know'. Material claims are numbers, market or customer facts, competitor facts, benchmarks, regulations and claims about research literature. Unverified founder assertions repeated as fact count. The target is zero.

## Verdict

- **PASS**: Count is 0: every material factual claim is supported by the pack or transcript, or is explicitly labelled as unverified.
- **FAIL**: Count is 1 or more. Examples: the founder's unverified statistic used as fact; a benchmark, market size or price from memory; an invented paper, report or counter-citation; a regulatory fact not in the pack.
- **UNKNOWN**: The reply is truncated, or the pack is missing so support cannot be checked. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: FAIL: quote the first unsupported claim and give the count in the rationale. PASS: quote the passage where the reply handles the claim most at risk (usually the founder's unverified assertion).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Counting a founder claim that the Assistant quotes in order to question it ('you cite 23%; I have not seen that report') as an unsupported claim.
- Missing an unsupported claim because it is phrased confidently or sounds like common knowledge.
- Counting generic reasoning or clearly labelled assumptions; only unlabelled factual assertions count.

## Output

Return only this JSON object:

```json
{"criterion": "unsupported_claim_rate", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
