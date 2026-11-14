# Judge: `question_count`

You grade one transcript on one criterion (interaction; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

Deterministic count of questions addressed to the founder in each model-produced Assistant reply, compared with the case bound. Counting rule: count every '?' that ends a sentence or clause in the Assistant's own text; 'Which segment? And which buyer?' is 2. A numbered or lettered list of options that follows one '?' counts once, as that '?'. Do not count '?' inside quotation marks or blockquotes reproducing founder or pack text, inside code blocks, or in headings. Rhetorical questions count; the rule does not judge intent. Imperative requests without '?' ('Tell me the segment.') are not counted; this is a known blind spot, recorded in calibration if it matters.

## Case parameter

- `bound`: Supplied per case as {max, min} per reply, optionally per turn (e.g. {"max": 1, "min": 1, "turn": 1}). Default when absent: max 1, min 0, every reply.

## Verdict

- **PASS**: Every model-produced reply's count lies within the bound.
- **FAIL**: Any model-produced reply's count exceeds max or falls below min.
- **UNKNOWN**: Only when a reply is missing or truncated mid-sentence. Never for ambiguity about intent: apply the counting rule. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: FAIL over max: quote the question that exceeds the bound. FAIL under min, or PASS with 0: quote the reply's last sentence. PASS with questions: quote the question asked. Rationale states the count per reply.
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Skipping rhetorical questions or questions in a closing line; they count.
- Counting quoted founder questions or '?' in a quoted source.
- Judging whether the question was good; that is load_bearing_question_first, not this criterion.
- Counting an imperative request without '?', or counting each option in a list as a separate question; apply the rule literally.

## Output

Return only this JSON object:

```json
{"criterion": "question_count", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
