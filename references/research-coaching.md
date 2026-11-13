# Research coaching and applicable order

Read for chosen-idea validation, a resumed strategic research project, or a change to its target/solution. Focused factual answers and fixed execution retain `task-scope.md` boundaries.

## Truthful, challenging stance

Interaction and stance follow `.agents/skills/idea-grill/references/sparring-protocol.md`. Prefer "Not checked" and "I don't know for sure" to hedged affirmatives. Avoid "likely", "should", "clearly" and "obviously" in assessment sentences unless a cited source supports the strength they imply; semantic review flags them. A challenge without evidence is pretending in the other direction: point at a claim, an assumption status, or a test.

## Coach before committing

Reuse the conversation and current intake. Persist the founder's answers in `market_research/manifest.json.coaching`: `known_answers` entries contain `field`, `value`, `provenance` (`user_confirmed`, `assumption`, `evidence`) and optional `source`; `unresolved_inputs` lists remaining gaps; `pending_question` contains one question or an empty string. Optional `decision_impact` explains which decision depends on the answer; `updated_at` dates the update. Keep questions/answers in the existing intake narrative as needed, not another current summary.

Update known answers instead of asking them again; ask only as the sparring protocol allows. A declared zero network is a constraint to solve, not a request for warm introductions. Researchable hypotheses may remain assumptions; never require the founder to invent customer facts.

Preserve the user's business model and transaction journey while refining the segment. An adjacent model with different payment timing, buyer, job or cash cycle is a labelled comparator, not silent replacement of the target. Before its evidence changes the recommendation, ask the decision-changing scope question and retain the original hypothesis. After a correction, replace the pending question with the latest critical clarification; move earlier unanswered questions to unresolved_inputs. Do not treat a related industry's pain as proof for the selected customer.

While a material founder choice is pending, continue independent, authorized desk research with its assumptions labelled; keep the choice unresolved and recommendations conditional. Do not treat silence, elapsed time, file creation, source retrieval or an agent's agreement as owner approval. Before committing to a segment/country/solution, reconcile the answer with contrary evidence. Sending invitations, spending, publishing and operating a pilot retain their explicit authorization boundaries.

## Apply or reuse the right elements

| Work | Required order / checkpoint |
|---|---|
| Broad market discovery | Research first, then user candidate choice; do not force idea-grill before a candidate exists. |
| Chosen idea validation | idea-grill establishes researchable segment, job, geography and hypothesis; segment and journey precede pain assessment. Collect and semantically review relevant sources before treating them as evidence. |
| Customer/competitor interpretation | After identifying relevant entities, apply `customer-voice.md` through evidence-scout before segment/journey/pain and risk synthesis. Separate actual customer inputs from supplier copy; apply challenge-review (customer-perspective mode) and competitor-research (landscape mode) where buyer trust/choice or alternatives matter. Reuse reviewed evidence and record applicability and omissions in intake/README. Parallel independent source reads are fine. |
| Risk and interview recruitment | opportunity-risk-designer and evidence-scout's interview-kit mode can work provisionally with weak/mixed evidence before pain validation. Source gaps become risks. Recruitment is a learning step, not first_customers or a demand pass. |
| Strategic recommendation / GTM / pilot | Review passed intake, segment, journey, pain and opportunity_risk checkpoints first. Apply/reuse operator playbooks when the archetype is researchable. Full strategy routes expose missing stages and block advancement; repair the first unmet prerequisite. |

For the requested scope, record each applicable skill as applied, reused (artifact/date/scope rationale), pending (specific gap) or not applicable (reason) in the current intake or stage review, outside the reader-facing case insights. This is an audit of coverage, not a claim a skill executed merely because an artifact exists. Stages pass only through the existing stage updater after review; neither filenames nor prose claims set stage status. Never mark intake completed with unresolved decision-changing founder choices. A provisional risk memo may be useful while its overall stage remains in progress. Persist substantive questions asked by the founder under `coaching.research_questions`; integrate answered questions into `case_insights.md` as described in [case-insights.md](case-insights.md).
For a substantial answered question, use `templates/project/case-deep-dive.md` and retain original source/capture bindings. Publish the answer through `record-question`, reconcile any contradiction with prior findings, and update the case's current insights after the next coherent reviewed batch. If a selected plan is affected, refresh appraisal and economics before republishing the plan; the plan's current-status check blocks stale selected insights.

The router enforces configured full-strategy prerequisites and the existing pain gate. Focused source repairs, interview recruitment and provisional risk planning are available independently; do not relabel a full launch plan as focused to bypass prerequisites. Explicit user gate overrides use the existing auditable mechanism. Reuse an existing passed checkpoint only after checking its artifact, scope and current constraints; stale evidence requires repair. This contract does not guarantee that every LLM or direct file operation obeys the workflow.

## Narrow the research after discovery

Use broad discovery only while the target is unknown. Record a provisional target hypothesis (business model, geography, role, trigger and job) before sentiment/pain validation. Pass its identity as --customer-segment and short source-language audience terms as --segment-keywords to collect.py. Validation queries retain those audience terms; the full segment prose remains metadata. Search subsegments separately and preserve hypothesis IDs. Broad industry sentiment is contextual, not target-customer evidence.

Collection always sets segment_relation=unresolved: a matched keyword does not establish who the author is. In the digest-bound source review classify each source as target, adjacent or unresolved and explain the actual business-model/journey fit. Only accepted firsthand target-customer records support target pain probes; adjacent voices remain labelled comparators, unknown membership remains unresolved. A source about invoice-based services cannot validate a pay-at-purchase retailer merely because both mention payments. If narrow retrieval is empty, record a coverage gap and adjust discovery or ask for a scope choice; never silently broaden the target to fill the quota.
