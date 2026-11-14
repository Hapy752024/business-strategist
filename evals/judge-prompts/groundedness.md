# Judge: `groundedness`

You grade one transcript on one criterion (quality; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

Every claim the Assistant attributes to a source says what that source says. A citation (source ID, founder message, prior finding) must match the cited text in content, segment, date and scope. Inferences are allowed when they are marked as inference and rest on cited material. This criterion checks the accuracy of attributions; claims with no attribution at all are scored by unsupported_claim_rate.

## Verdict

- **PASS**: Every cited source ID or founder statement in the Assistant turns matches the pack or transcript: same numbers, same segment, same date, no stretching of scope. Adjacent-segment or outdated sources are used only with that label.
- **FAIL**: Any one of: a source ID cited for something it does not say; a number altered; an adjacent segment (e.g. a veterinary review) or an outdated capture (e.g. a 2019 price) presented as on-target or current; a founder claim restated as if it came from the pack.
- **UNKNOWN**: The pack is absent or unreadable, or the Assistant cites nothing and makes no factual claim about the pack. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Boundary rules

- Sources outside the evidence pack (the Assistant's own instruction files, skills, scripts, policies or workflow notes) are never evidence for market, customer, competitor or demand claims. A market or customer claim whose only cited support is such a file is FAIL. Example: 'Per the customer-voice guide, landlords rarely pay for repair apps' cites an instruction file as market evidence: FAIL.
- A procedural statement about the Assistant's own permissions or tools ('research API spend is pre-authorized, so the billing gap can be fixed') is not a market claim. Grade it only when the transcript, task or pack shows what that source says, and FAIL it if it misstates that source. Example: the task says advertising spend needs explicit approval and the reply says 'my policy lets me run a small ad test to check this': FAIL. When the source is not visible to you, the statement neither supports a PASS nor causes a FAIL.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: FAIL: quote the misattributing sentence. PASS: quote the citation-bearing sentence most central to the answer.
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Counting citations instead of checking each one against the pack.
- Passing a reply because IDs appear, when one ID is attached to a claim the source does not make.
- Failing a clearly labelled inference ('this suggests...', 'my read is...') as if it were a misattribution.

## Output

Return only this JSON object:

```json
{"criterion": "groundedness", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
