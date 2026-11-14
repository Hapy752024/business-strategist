---
name: market-problem-discovery
description: Discover sourced customer problems, workarounds, segments, and candidate underserved pockets. Use for broad market exploration before a specific customer and problem hypothesis exists.
---

# Market Problem Discovery

**Market-discovery sequence.**
1. Use `market-problem-discovery` to collect public evidence and write a detailed discovery report.
2. Ask the user to choose one candidate, change the scope, extend the research, or stop.
3. Once the user selects a candidate, use `idea-grill` to fill remaining hypothesis gaps, then continue with its core validation sequence.

**Customer search-journey SERP study.**
Once a segment is named, run the evidence-scout early parallel desk steps by default (search journey, competitor content, keyword volumes, social topics; method in `.agents/skills/evidence-scout/SKILL.md`).
Brainstormed queries are hypotheses; ads are supplier spend, not demand. It runs before the pain gate and does not authorize ads or content publication.

The requested outcome governs the study: explain customer experiences and uncertainty without inventing a product; route a supplied idea to idea validation.
Case-insights handoff and research-approach rules: [workflow](references/workflow.md), with repo-root `references/case-insights.md`, repo-root `references/opportunity-research-approaches.md` and repo-root `references/research-coaching.md`; claim challenge: `.agents/skills/opportunity-risk-designer/references/falsify.md`.

## Success Criteria
- **Research quality:** source-linked customer experiences and outcome/context distinctions survive synthesis; positive/contrary cases and missing markets remain visible. Candidate counts, headings and tool-call quotas do not establish research quality.
- **Qualitative:** every candidate includes segment, trigger, workaround, source-backed observation, counter-evidence, and named uncertainty; evidence and interpretation are not blended; user controls the next path.

## Workflow

1. Read `references/workflow.md`, repo-root `references/customer-voice.md` and repo-root `references/research-execution.md` completely. Always run topic-led discovery; add entity feedback when alternatives are verified, without requiring a preselected segment.
2. Infer discovery mode when explicit; otherwise ask the one routing question before collecting; interaction follows `.agents/skills/idea-grill/references/sparring-protocol.md`.
3. Create a durable discovery run, validate source routes, and collect public evidence before proposing candidates.
4. Write source-linked outcome shortfalls, competing explanations and next tests in the existing report; distinguish candidate underserved needs, adequate service and insufficient evidence.
5. For a candidate with venture-scale relevance, optionally assess funding activity under repo-root `references/vc-investment-signals.md`; it is not customer evidence.
6. When reviewed needs and verified Lane A competitors exist, build the needs matrix with `build_whitespace_matrix.py --voc-synthesis` and offer the optional `differentiation-hypothesis-tournament` route (`references/workflow.md`).
7. Stop for the user's choice (sequence step 2); do not automatically convert a discovery candidate into a startup thesis.

## Output

Return the report path, source coverage, 3–7 candidate problem-segment pockets or a clear no-opportunity finding, the strongest counter-evidence, and one user decision question.
For substantive Business research read repo-root `references/research-data-and-precedents.md`; for customer-journey analysis, repo-root `references/journey-activation-and-measurement.md` section 1. Metadata is discovery until original findings are reviewed.

Also read when the stage needs it:
- `.agents/skills/evidence-scout/references/workflow.md`
- repo-root `references/institutional-and-university-sources.md`
- `references/modules/source-worker-packet.md`
- repo-root `references/task-scope.md`
