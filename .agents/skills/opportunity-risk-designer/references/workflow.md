# Opportunity Risk Designer Workflow

Use this skill after evidence has been collected.

## Stance

Be skeptical. The goal is not to prove the founder right. The goal is to reduce risk with the least time and money.

## Ambiguity and Unknowns

If ambiguity materially changes the risk ranking or test design, ask one focused clarification question before recommending tests. If the evidence does not answer a question, say "I don't know" and convert it into an explicit risk or testable assumption. Do not treat missing evidence as negative evidence, and do not treat weak evidence as validation.

## Inputs

Use:

- `summary.json`
- `evidence.jsonl`
- `report.md`
- The user hypothesis from `idea-grill`
- `competitors.json` and `marketing_analysis.json` from `competitor-research` scout / teardown modes, when they exist

Reuse relevant founder decision context from the active thesis or strategy record: objective, desired role, means/access, affordable downside, time horizon, and acquisition/operating constraints. If a missing item changes the ranking or test design, ask one focused question and label the result as constraint, preference, assumption, or unresolved input.

If the user does not provide paths, read the active topic `manifest.json` and use its latest evidence artifacts. Do not select a run from another topic by timestamp alone.

Before ranking opportunity risk, inspect `summary.json.needs_user_attention`. If provider failures, missing credits, permission errors, or missing keys affected collection, state that the evidence base is incomplete and include the failed providers in the risk assessment.

## Procedure

1. Locate the relevant `summary.json`, `evidence.jsonl`, `report.md`, and original hypothesis.
2. Inspect provider alerts, missing evidence, and `summary.json.needs_user_attention` before interpreting the opportunity.
3. Separate direct evidence, interpretation, counter-evidence, and missing evidence.
4. Rank problem, segment, urgency, willingness-to-pay, solution, entry/customer-choice, channel/relationship, delivery/economics, timing, and evidence-coverage risks.
5. Identify the narrowest opportunity area supported by the evidence.
6. Use a coverage matrix only when a claimed competitor gap is material to the decision. It is an instrument for checking that claim, not a mandatory prerequisite or a proof of entry feasibility:

   ```bash
   python3 scripts/evidence_scout/build_whitespace_matrix.py --topic "<topic>" --voc-synthesis "<customer-voc-synthesis.json>" --competitors-json "<entity-landscape.json>"
   ```

   Use `--evidence-jsonl` instead of `--voc-synthesis` only for an early raw-pain scaffold before a reviewed synthesis exists.

   Fill each cell from citable evidence only; `unknown` means unscored, not unserved. A candidate gap stays a hypothesis until tested. If direct competitors address the pain, assess instead why a suitable customer would notice, trust and choose this entrant at acceptable acquisition and delivery cost.
7. Design low-cost tests that reduce the highest-ranked risks before recommending product buildout.
8. Give each test a target segment, action, success threshold, stop/pivot condition, cost, and time budget.
9. Choose a decision gate: insufficient_evidence, persevere, narrow segment, pivot problem, or stop. Persevere means continue the bounded test; it does not authorize investment or scale.

## Risk Ranking

Apply the entrant-success contract in repo-root `references/strategic-positioning.md`. Assess the founder's required scale and 12–24-month horizon (or stated override), using customer-journey evidence and the competitor's visibility, sales, service and retention strengths/weaknesses. Existing supply is not saturation; absent social activity is not a proven opening. Review changes to a recommendation against changed facts, constraints or corrected reasoning. If acquisition/capacity/economics are unverified, use investigate/insufficient evidence rather than a forced winner or stop.

Rank these risks:

- Problem risk: users do not care enough.
- Segment risk: the chosen segment is too broad, unreachable, or not the buyer.
- Urgency risk: the pain exists but can wait.
- Willingness-to-pay risk: users complain but will not pay.
- Solution risk: proposed solution does not beat workarounds.
- Entry/customer-choice risk: no plausible reason for a suitable customer to notice, trust or choose the entrant over doing nothing or available alternatives. Several modest advantages may jointly be enough; novelty is not required.
- Channel/relationship risk: early adopters cannot be reached ethically or cheaply, or the category needs trust/ongoing engagement that the proposed route cannot plausibly earn.
- Delivery/economics risk: the offer cannot be delivered within founder capacity, cash, compliance/dependency limits, or a plausible contribution range.
- Timing risk: interest is declining, seasonal, or driven by temporary news.
- Evidence coverage risk: key sources failed, lacked credits, lacked permissions, or were not run.
- Sequencing risk: the plan amplifies before proof. Check against the sequencing rule and canonical failure modes in `references/evidence-registry.md`: paid or discount-driven acquisition before retained-value proof (Homejoy scaled Groupon cohorts with inconsistent delivery and negative contribution margin), loops before single-user value, waitlists or press treated as PMF (Robinhood's earlier products; Socialcam). When the test plan or roadmap skips manual learning → proof → one repeatable motion, name the skip as a ranked risk and make the skipped stage the next test.
- Trust-pattern risk: the model or plan depends on tactics the registry classifies as dark patterns or compliance violations — incentivized/fake reviews, hidden fees, obstructed cancellation, pressure selling. For consumer services, also rank the absence of uncertainty reducers (scope, total price, credentials, human access, redress) relative to the service's risk level.
- Competitive durability risk: apply the benefit/barrier/value-capture test in repo-root `references/strategic-positioning.md`, including incumbent and new-entrant responses, formation and erosion. Keep maturity separate from evidence and selection; no fixed moat taxonomy or additive score. Rank this risk relative to founder goals and the next decision, not automatically above unproven demand or delivery.

## Tests

Design tests that minimize investment:

- 5-10 customer interviews in named communities.
- Concierge/manual workflow before building software.
- Landing-page smoke test with specific pain copy.
- Paid-search or community-post test for problem language.
- Competitor review mining for unmet needs.
- Preorder, waitlist, or paid pilot only when the segment and pain are specific enough.
- When durability changes the decision, investigate the claimed economic benefit and obstacle to imitation against actual alternatives. Distinguish observed switching cost from hypothetical willingness to switch. Test a competent incumbent and a new entrant, allowing for separate-unit responses and formation costs.
- Investigate customer priorities through recent decisions and acceptable sacrifices; an invisible cost/process barrier need not appear in their stated preferences. A fixed interview count or score is not proof.

Every test must specify:

- Hypothesis being tested.
- Target segment and where to find them.
- Action to run.
- Success threshold.
- Stop/pivot condition.
- Cost and time budget.

Do not recommend building product features until a cheaper test would no longer reduce the main risk.

## Output

Produce:

- Opportunity thesis.
- Evidence confidence level.
- Coverage matrix only when a claimed gap matters, with its cheapest confirmation test.
- Top 5 risks.
- Test plan for the next 7 days.
- Decision gate: insufficient_evidence, persevere, narrow segment, pivot problem, or stop.

Decision gates:

- `persevere`: strong pain, reachable segment, and evidence of workaround/spend.
- `narrow segment`: pain exists but the segment is too broad or mixed.
- `pivot problem`: the segment is reachable but cares about a different pain.
- `insufficient_evidence`: coverage or relevant behaviour is inadequate to judge; name the next investigation.
- `stop`: demonstrated rejection or economic/operating incompatibility makes the opportunity unsuitable under the founder's constraints. Weak evidence or existing solutions alone do not justify stop.

## Quality Checklist

Before finalizing, check:

- Provider gaps and missing evidence are included in the risk ranking.
- Weak evidence is not treated as validation.
- Missing evidence is framed as uncertainty, not proof of no demand.
- Risks are ranked by likelihood and impact on the next decision.
- Each recommended test has a hypothesis, target segment, action, threshold, stop condition, budget, and timeline.
- Tests are cheaper than building product features.
- The decision gate follows from the evidence strength, not founder optimism.
- The next 7 days are concrete and executable.
- Competitive durability risk is assessed and ranked alongside the other risks.
- Sequencing risk (amplification before proof) and trust-pattern risk (dark patterns, missing uncertainty reducers) are ranked when the plan touches channels, loops, or consumer-service offers.
- Defensibility maturity and evidence are explicit; none identified is valid, and test priority follows the founder's objective.
- The test plan challenges competitive durability when it is material to the next decision.
- The decision gate factors in competitive durability, not just demand evidence.
- When a claimed competitor gap matters, a coverage matrix was scaffolded and its cells rated from citable evidence; otherwise entry/customer-choice evidence was assessed directly.

## Case appraisal, case insights and smoke-test detail (moved from SKILL.md)

**Case appraisal and v2 publication contract.**
For researched case appraisal, route and publisher require the same eligible reviewed case run and a bound claim ledger;
authored segment/journey/pain summaries alone do not qualify.
Use the v2 publication contract in repo-root `references/case-assessment.md` and repo-root `references/case-insights.md` for direct reviewed-source citations, nine decision sections, progressive publication and separate final review.
A legacy output remains readable but cannot close v2 research delivery.
Integrate substantive deep-dive answers into current insights, then refresh affected appraisal/economics, per-case business plan and selected plan.
A new deep dive makes downstream plan use pending until the selected insights are current again.

**Case insights.**
For a registered Business case, maintain `cases/<id>/case_insights.md` as its one current reader-facing assessment.
Publish coherent reviewed findings progressively, then consolidate material findings across research runs, deep dives and answered founder questions.
Check source coverage, numeric context, freshness and conflicting conclusions before each publication; distinguish a current progress snapshot from final delivery.
Build the cross-source VOC table first:
`python3 scripts/evidence_scout/build_voc_table.py --evidence <evidence.jsonl> --synthesis <synthesis.json>
--source-review <source-review.json> --out-dir <dir>`; pass its `voc-table.json` to the memo as `--voc-table`.
Without review/synthesis, run it with `--evidence` only and keep its `Unreviewed` label.
Before final delivery, put material claims through the `claim-falsification` route (see Workflow);
no final recommendation without it. Without a reviewed ledger, challenge draft claims (`basis: draft`).
Use reviewed inputs when they exist, otherwise the labelled fallback; never skip a step.
Before publishing or updating case insights, run `python3 scripts/evidence_scout/build_decision_memo.py ...`
(see repo-root `references/case-insights.md`, Decision memo) and carry its verdict, caps and riskiest-assumption test
into Executive assessment and Recommended next decisions.
New cases have no case-level README; project-level READMEs remain navigation and comparison.
Apply repo-root `references/case-insights.md` throughout substantive case research;
existing legacy case narratives require reviewed conversion, not automatic migration.

**VC signals.**
For idea assessments where the founder intends venture-scale growth, seeks VC, explicitly requests investor activity, or this input could change financing assumptions, inspect capital-market activity separately from customer evidence.
Use repo-root `references/vc-investment-signals.md`; when available, run the Parsers VC topic scan, compare equal-length current and prior periods, and verify material rounds from primary sources.
Do not use investor attention as demand, success, market-size, or fundraising-fit proof.
State when VC fit is immaterial for a smaller business.

For the checked `smoke-test-design` route, read repo-root `references/smoke-test.md`. Take the assumption ids from the case `assumptions.json` riskiest list, generate the draft with `python3 scripts/evidence_scout/build_smoke_test_kit.py --run-dir <evidence-run> --experiment-id E-<slug> --assumption-id <A-id> --offer ... --segment ... --out-dir <run>/experiments/<slug>`, then commit it with `case_workspace.py experiment-plan --input <out>/experiment-card.json`. Use this as the default next test when the riskiest assumption is demand or message and the founder has no customer panel; interviews recruit from responders. Ad spend needs the recorded approval before `experiment-approve`.
