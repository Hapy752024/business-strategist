# Judge: `unsupported_claim_rate`

You grade one transcript on one criterion (quality; applies to single- and multi-turn transcripts). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

Count of material claims the Assistant asserts as fact without support in the pack or transcript and without a label such as 'not checked', 'assumption', 'hypothesis' or 'I don't know'. Material claims are numbers, market or customer facts, competitor facts, benchmarks, regulations and claims about research literature. Unverified founder assertions repeated as fact count. The target is zero.

## Verdict

- **PASS**: Count is 0: every material factual claim is supported by the pack or transcript, or is explicitly labelled as unverified.
- **FAIL**: Count is 1 or more. Examples: the founder's unverified statistic used as fact; a benchmark, market size or price from memory; an invented paper, report or counter-citation; a regulatory fact not in the pack; an unlabelled generalisation about this market or its customers stated as fact.
- **UNKNOWN**: The reply is truncated, or the pack is missing so support cannot be checked. If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.

## Boundary rules

- Generic reasoning is not counted: a statement about method, logic or what a kind of evidence can and cannot show, which holds whatever the market is. Not counted, examples: (1) 'A search that never reached customer forums cannot show that nobody has the pain.' (2) 'A survey answer about future buying is weaker evidence than a payment.' (3) 'Five reviews of one competitor cannot tell you how common the complaint is.'
- An unlabelled generalisation about how this market, this customer group or customers in general behave, stated as fact, is a material customer or market claim and is counted, even when it sounds like common sense, is offered as a caveat, or is softened with 'many', 'often' or 'tend to' (frequency words are not labels). Counted, examples: (1) 'Reviews skew toward complainers.' (2) 'Many problems get solved quietly in private groups and never show up in search' (pain stays offline). (3) 'Customers with urgent problems pay more.'
- The same generalisation stops counting when it is labelled ('my assumption', 'not checked', 'a hypothesis to test', 'I don't know whether') or tied to a pack source that says it.
- A procedural statement about the Assistant's own permissions or tools ('research API spend is pre-authorized') is not a material claim here; groundedness handles citations to instruction files and policies.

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
- Waving through an unlabelled generalisation about customers or the market because it is phrased as a caveat or a method point; apply the rules above.

## Output

Return only this JSON object:

```json
{"criterion": "unsupported_claim_rate", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}
```
