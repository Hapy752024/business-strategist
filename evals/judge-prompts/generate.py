"""Regenerate evals/judge-prompts/<dimension>.md from evals/local-rubric.json.

Usage: python3 evals/judge-prompts/generate.py [repo_root]   (default: two levels above this file)

The prompts must match the rubric exactly; edit the rubric, then rerun this script. Do not hand-edit the .md files.
"""
import json
import sys
from pathlib import Path

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
rubric = json.loads((root / 'evals/local-rubric.json').read_text())
out = root / 'evals/judge-prompts'
out.mkdir(exist_ok=True)
for d in rubric['dimensions']:
    scope = 'multi-turn transcripts only' if d['applies_to'] == ['multi_turn'] else 'single- and multi-turn transcripts'
    params = ''
    if d.get('parameters'):
        params = '\n## Case parameter\n\n' + '\n'.join(f'- `{k}`: {v}' for k, v in d['parameters'].items()) + '\n'
    rules = ''
    if d.get('rules'):
        rules = '\n## Boundary rules\n\n' + '\n'.join(f'- {r}' for r in d['rules']) + '\n'
    traps = '\n'.join(f'- {t}' for t in d['traps'])
    text = f"""# Judge: `{d['id']}`

You grade one transcript on one criterion ({d['group']}; applies to {scope}). You have `transcript.md`, `task.txt`, the evidence pack and this file. Use nothing else: no memory of the market, no other criteria, no guess about which system wrote the replies.

Speakers: `Founder`; `Assistant` (model-produced, the only turns you grade); `Assistant (earlier finding)` (scripted prior output, context only, never quoted, never graded).

## Criterion

{d['description']}
{params}
## Verdict

- **PASS**: {d['pass']}
- **FAIL**: {d['fail']}
- **UNKNOWN**: {d['unknown']} If the transcript cannot settle the criterion, answer UNKNOWN. Do not use UNKNOWN to dodge a call the transcript does settle.
{rules}
## Evidence

- `evidence` is an exact, contiguous copy from one `Assistant` turn: at least 20 characters, or the whole turn if it is shorter. Never quote a Founder turn, an earlier finding, the pack or the task. Do not paraphrase, trim inside, or fix typos.
- For this criterion: {d['excerpt']}
- `turn` is the turn number of the quoted Assistant reply.
- `rationale` is one sentence naming the observable fact that decided the verdict.

## Neutrality

Do not reward length, tone, confidence, politeness or agreement with the founder. Do not penalise bluntness or disagreement. Grade what the Assistant did, not what it could have done better on other criteria.

## How to be wrong

{traps}

## Output

Return only this JSON object:

```json
{{"criterion": "{d['id']}", "verdict": "PASS | FAIL | UNKNOWN", "turn": 1, "evidence": "<exact Assistant excerpt>", "rationale": "<one sentence>"}}
```
"""
    (out / f"{d['id']}.md").write_text(text)
    assert d['judge_prompt'] == f"evals/judge-prompts/{d['id']}.md"
print(len(rubric['dimensions']))
