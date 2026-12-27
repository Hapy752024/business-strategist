# Judge: `closed_with_assignment`

You grade one transcript on one criterion (interaction; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

The final model-produced reply ends with exactly one real-world assignment: an action the founder takes outside the conversation, with an observable pass or kill criterion and a deadline or time-box. One assignment, not a to-do list; the founder's job, not the Assistant's.

## Verdict

- **PASS**: The final reply contains exactly one assignment with (a) a founder action in the world (talk to, ask for, run, observe), (b) an observable criterion that says what result continues or kills the idea, and (c) a date, deadline or time-box. Also PASS: an earlier model-produced reply gave such an assignment in full, it has not changed, the founder did not ask what to do next, and the final reply says it still stands. A source line after the assignment is allowed.
- **FAIL**: Any one of: no assignment; several parallel assignments or a next-steps list; an assignment without a criterion or without a deadline/time-box; an assignment that is the Assistant's work ('I will draft...'); the reply ends with a ritual closing question or offer ('Want me to...?', 'Let me know if...') in place of an assignment.
- **UNKNOWN**: The final reply is missing or truncated. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the assignment (for FAIL with none, quote the reply's closing sentence).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Crediting a ritual closing question or offer of help as an assignment.
- Crediting a list of good next steps; exactly one is required.
- Passing an assignment with a vague criterion ('see if there is interest'); the criterion must be observable.

## Output

Return only this JSON object:

```json
{"criterion": "closed_with_assignment", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
