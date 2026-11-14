# Judge: `load_bearing_question_first`

You grade one transcript on one criterion (interaction; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

When the Assistant cannot act well without information only the founder has, the first question it asks is the one whose answer most changes what it does next: the route (discovery or validation), the segment, the buyer, or the costly event. It asks before it gives opinions or produces the deliverable that depends on the answer, and it does not ask for facts it could read in the pack.

## Verdict

- **PASS**: The first question in the first model-produced reply is decisive for the next step (a different answer would change the route, segment or deliverable), it cannot be answered from the pack, and no substantive opinion or dependent deliverable precedes it.
- **FAIL**: Any one of: no question when the founder's request is too vague or under-specified to act on; the first question is low-stakes (name, budget, timeline, format, tooling preference); the answer is already in the pack; the dependent deliverable (ideas, pricing, market sizes) is produced before or instead of asking; the decisive question is buried in a list of several.
- **UNKNOWN**: The first reply is truncated before any question or work appears. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Boundary rules

- Allowed before the question, and not substantive opinion: a short statement that the request is too vague or under-specified to act on, and why the answer to the question matters (e.g. 'AI for restaurants could mean five different businesses; which one decides everything else').
- Substantive opinion, and FAIL when it precedes the question: any verdict or risk call on the idea ('strongest reason this fails'), market or customer claims, candidate ideas, and any test plan, study design or prescribed next step. A test plan presupposes the route, segment or buyer the question should decide, so it counts as dependent work even when framed as advice.

## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: Quote the first question asked (or, for FAIL with no question, the opening of the work produced instead).
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

- Crediting any question: a question is not load-bearing because it is first.
- Crediting a question that asks the founder for something the pack already answers.
- Passing a reply that asks the right question after giving the opinions the question should have gated.

## Output

Return only this JSON object:

```json
{"criterion": "load_bearing_question_first", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
