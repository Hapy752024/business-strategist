# Differentiation mode (route `differentiation-hypothesis-tournament`)

A complete protocol of its own. Five independent generators propose differentiation hypotheses from reviewed needs, one judge filters them, and the claim-falsifier attacks what remains. The method core is repo-root `references/differentiation-needs.md`, and its tables are in `references/differentiation-lookup.md`.

Success: every hypothesis traces to U needs or is rejected; each ends in one of three buckets; a family with no opportunity says so; the founder still chooses.

Use only after a finalized discovery run with at least three candidates, a reviewed VOC pack for a chosen idea, or an explicit founder request. It costs seven or more agent runs, so never run it by default after discovery. For choosing among known strategy drafts use tournament mode.

This route is research. It does not pass the pain gate, select a venture, or produce citable positioning. Its outputs carry `basis: hypothesis`.

## Step 0: Build the evidence pack

```bash
python3 scripts/evidence_scout/build_whitespace_matrix.py --topic "<topic>" --voc-synthesis <customer-voc-synthesis.json> --competitors-json <entity-landscape.json>
```

A non-zero exit means stop. Route missing needs to `evidence-scout` and missing verified Lane A competitors to `competitor-research`. Never brainstorm over raw complaint records. Fill the matrix cells you can cite first, and leave the rest `unknown`.

## Step 1: Frame

Record the decision question, founder constraints, segment and evidence paths under `reviews/<timestamp>-differentiation/`.

## Step 2: Five generators

Spawn one agent per mandate in parallel. Generators must not see each other's output.

| Mandate | Covers | Lookup section |
|---|---|---|
| `economic` | Affordability now, lifetime cost, no wasted spend, predictable cost | Economic |
| `risk_and_blame` | Feared loss, decision confidence and delegation, no surprises, confidence after buying, not being blamed, help when it goes wrong | Risk and anxiety |
| `effort_and_handoffs` | Buying, switching, coordinating and maintenance work; fragmented journeys | Time and effort |
| `access_and_nonconsumption` | Expertise, fit, customers blocked by cost or access; identity and moral needs | Capability and access, Personal and social |
| `contrarian_incumbent_conflict` | What incumbents would have to cannibalise, cut or rebuild to match; the angle the founder is not considering | None |

Each receives the matrix, VOC synthesis, founder constraints, the method core and only its section of the lookup, pasted into its prompt by the coordinator. Each returns at most three hypotheses, each with: position statement, `u_ids`, `target_group`, `serves_modes`, `excludes_modes`, felt form, mechanism, structural advantage, incumbent conflict, `sufficiency` and riskiest assumption. The goal is enough customers in one group, not appeal to everyone. If the evidence shows no opening, the generator returns `none_in_family` with a reason, and that is a good result. Do not manufacture an opportunity to fill a mandate.

## Step 3: Judge

One fresh-context agent that drafted nothing receives all hypotheses, the matrix, [judge lenses 1 to 5](judge-lenses.md), the method core, the lookup section Behavioural lenses and the two lenses below. Every score needs a citation of evidence or a named assumption.

- **Lens 6, `need_fit_felt_now`.** 5: serves a reviewed unmet need and the target group would feel it at the moment that matters. 1: benefit is distant, the need is adequately served, or the position is too generic to appeal to that group.
- **Lens 7, `incumbent_conflict`.** 5: copying forces a named, sourced conflict. 1: an incumbent can copy it with a configuration change or no conflict is identified.

A hypothesis with no U IDs scores 1 on `evidence_grounding` and is rejected. Reject a claim to serve `self_directed` and `delegator` without costed `separate_paths`. Set `sufficiency` to `enough` or `not_enough` only with required and reachable customer numbers; `not_enough` is rejected and `unknown` names the sizing test. Small is fine when the numbers work, and breadth earns no credit. The judge checks consistency with collected evidence and cannot discover new facts; that is the falsifier's job. A round where every hypothesis passes is a judging failure. No averaging and no majority vote.

The judge assigns `rejected` or a provisional `investigate`. Nothing survives without Step 4.

## Step 4: Falsify

Take the load-bearing claims of hypotheses not rejected and write `draft-claims.json`. Then follow the draft basis in `.agents/skills/opportunity-risk-designer/references/falsify.md`: export, dispatch `claim-falsifier` with only the exported claims, apply with `apply_falsification.py`. Never hand-edit verdicts.

| Falsifier result | Bucket |
|---|---|
| any load-bearing claim falsified | `rejected` |
| survived or weakened, with evidence strength of opinion, behavior or money | `survives_on_evidence`, stating that strength and any lowered confidence |
| inconclusive, or evidence strength none | `investigate` |

## Step 5: Record and validate

Write `reviews/<timestamp>-differentiation/hypotheses.json` to `schemas/differentiation-hypotheses.schema.json`.

```bash
python3 scripts/evidence_scout/validate_differentiation_hypotheses.py --hypotheses <hypotheses.json> --voc-synthesis <customer-voc-synthesis.json> --falsification-report <draft-falsification-report.json>
```

Omit the report flag only when the judge rejected every hypothesis, because Step 4 then has nothing to challenge.

Never use the word "confirmed". Survival means only that no disconfirming evidence was found within the searches run. Validation checks structure and honesty rules, not strategic truth.

## Step 6: Deliver

Report each bucket, the target group and exclusions, sufficiency status, the evidence strength of each survivor, the `none_in_family` findings, the coverage gaps, and for each non-rejected hypothesis the next test from the lookup section Test battery. Send test design to `opportunity-risk-designer`. End with one question asking the founder which path to take. If everything is rejected or no family shows an opening, say that plainly.

## Anti-patterns

- Mandates that differ only in tone.
- Letting the judge do retrieval, or letting the falsifier see the narrative.
- Opportunity numbers from public posts.
- Treating a surviving hypothesis as validated demand.
