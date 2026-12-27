# Agentic workflow improvement log

Single shared record for failures, problems and improvement candidates across this repository. Instructions in `AGENTS.md` require agents to maintain this file. Existing evaluation suites remain the executable evidence; this file tracks what to review and improve.

## How to use

- Use this file as the single shared log for observed agent/workflow failures, recurring friction, missing capabilities and improvement candidates. Check relevant open entries when starting related work. Record material issues when discovered or before handoff, including failures fixed during the task; do not log every routine success.
- Each entry records a stable ID, dates, area, priority, status, observed versus suspected cause, reproducible evidence, impact, next action and closure evidence. Mark a fix resolved only after the relevant checks pass; structural tests do not close live-quality or business-outcome gaps. Use sanitized repository-relative evidence links and synthetic examples.
- The log is a review backlog, not customer research evidence or a replacement for existing evaluation suites. Logging does not authorize unrelated implementation, external actions or spend.
- Search by symptom and component before adding an entry. Repeated incidents update the same ID and history.
- Use the next `WF-NNN` ID. Priorities: P1 incorrect completion, evidence integrity or data exposure; P2 workflow reliability/correctness; P3 improvement opportunity. State the impact rather than relying only on priority.
- Status: `open`, `in_progress`, `blocked`, `deferred`, `resolved`. A blocked/deferred entry needs the condition for resuming. An implemented change remains in progress until its relevant verification passes.
- Separate observed behavior from suspected causes. Include a minimal reproduction or evidence link, expected behavior, affected scope, owner/next action and dated closure evidence. Unknowns remain unknown.
- Retain resolved entries and their history. Reopen on recurrence. Preserve other agents' edits; reread the affected section before updating it. Never retain secrets or private customer data.
- During a workflow review, prioritize open/blocked items by impact and recurrence; validate older evidence before choosing work. Logging does not itself authorize implementation or external actions.

## Review queue

### WF-057 — Setup check fails where system Python has no pytest

- Priority/status: P3/resolved. First/last observed: 2026-12-27. Owner: Evaluation tooling.
- Observed: `python3 scripts/evaluate.py check` reports FAIL on a machine whose system Python has no pytest, because `scripts/validate_setup.sh` runs `python3 -m pytest`. The same suite passes through `uv`.
- Expected behavior and impact: a missing test tool should be named as such. A permanent false FAIL teaches people to ignore the check.
- Cause: confirmed; `scripts/validate_setup.sh:187` assumes pytest on system Python.
- Resolution/history: 2026-12-27 `scripts/run_tests.sh` runs the suite in five parallel parts with system Python or, without pytest, through `uv`; without either, the setup check says NOT RUN and still fails. Tests in `tests/test_run_tests_script.py`. `evaluate.py check` now reports PASS on the machine that failed before (`evals/local-runs/20261227T200836Z-c16d24f24fb6`, local only).

### WF-056 — Improvement log missed findings and table rows

- Priority/status: P2/resolved. First/last observed: 2026-12-27. Owner: Skill maintenance.
- Observed: findings of the 2026-12-27 work were only in untracked notes; eight entries (WF-013, WF-019 to WF-022, WF-025, WF-026, WF-029) had no table row, among them the open P1 entry WF-025; WF-011 had two different statuses; `AGENTS.md` asked only for failures.
- Expected behavior and impact: one complete log. A review that reads the table would have missed an open P1.
- Cause: confirmed; nothing compared entries with the table.
- Resolution/history: 2026-12-27 rows and entries added, `AGENTS.md` now asks for failures, friction and ideas before handoff, and `tests/test_improvement_log.py` fails when table and entries disagree. Remaining limit: no check can tell that a finding was never logged.

### WF-055 — Small review findings left open after the sparring-partner work

- Priority/status: P3/deferred. First/last observed: 2026-12-27. Owner: Skill and tooling maintenance. Resume when related code is touched or one of these is met in use.
- Observed in reviews; none loses or exposes data by itself:
  - Project repositories: `GIT_SSH_COMMAND` overrides a repository's own ssh command, so a second account needs an ssh host alias or HTTPS; `linked-repos.json` records commit `HEAD` for a nested repository without commits; `status` lists a leftover `.new-repository-*` folder; an unwritable `.git` is reported only at the next session; a workspace directly under `projects/_archive` is not refused by every command; push at every session start may prove too frequent.
  - Sparring log quoting: addresses in CSV rows, JSON keys, Markdown-escaped or emphasised text, or directly followed by some punctuation are rejected; an address inside a longer one can be accepted after a comma; a renamed copy of a scaffold file is accepted as evidence; whether the `--url` check is worth keeping should be decided after live use.
  - Sparring command line: a non-integer `--confidence` prints a long usage text; the positional command has no help; `selection decision conflict` does not say that a new `--decision-id` is needed.
  - Sparring protocol: no rule for a founder who already holds the result and invites a guess, or for the order of reframing and heading when both apply.
  - Reminders: a retired case with an unreadable folder is still listed; links to logs or case folders are followed.
  - Smoke test: a second import does not advance a known person's stage; one budget approval can serve a replacement card for another test.
  - Tests: push timeout, `status` command and `pending.json` under `business/` have thin coverage.
- Expected behavior and impact: minor friction or unclear messages.
- Next action: take these when nearby code changes.
- Resolution/history: 2026-12-27 moved here from local working notes.
- 2026-12-27 fixed the two signup points. A click is now its own stage (`clicked`), and `responded` means contact details were left; older cards without `clicked` keep their combined label. JSON files in experiment folders that hold email addresses as values are ignored, removed from the index, named at session start and, like tracked CSV or Excel exports, block a push when they are in the history. Tests in `tests/test_import_responders.py` and `tests/test_project_repo.py`. Remaining limits: an export with only names or phone numbers, or one outside an experiment folder, is not recognised.

### WF-054 — Starting the same new project twice at once made one command fail

- Priority/status: P3/resolved. First/last observed: 2026-12-27. Owner: Workspace tooling.
- Observed: three simultaneous `scripts/evidence_scout/init_project.py` runs for one new project failed with `publication revision conflict`, `pending publication` or `unmanaged root content exists`. Reproduced in a scratch copy in 4 of 5 rounds.
- Expected behavior and impact: all commands succeed and share one project. No data was lost, but parallel agents saw a false error.
- Cause: confirmed; creation takes several steps, and the lock covered each step rather than the whole.
- Resolution/history: 2026-12-27 `project_repo.creation_lock` lets one command at a time create a project. Tests in `tests/test_project_repo.py` start three commands at once. Remaining limit: two brand commands that build the same brand at the same moment are serialized only while the project is created.

### WF-053 — No reminder of due commitments after /clear

- Priority/status: P3/resolved. First/last observed: 2026-12-27. Owner: Claude Code hooks.
- Observed: the reminder hook ran only for the session start sources `startup` and `resume`.
- Expected behavior and impact: a conversation restarted with `/clear` also shows commitments that are due; otherwise they are missed until the next start.
- Cause: confirmed; the matcher in `.claude/settings.json` lacked `clear`.
- Resolution/history: 2026-12-27 matcher is `startup|resume|clear`, pinned by `tests/test_sparring_due.py`. Not yet seen in a live `/clear`.

### WF-052 — Project saving committed key and login files

- Priority/status: P1/resolved. First/last observed: 2026-12-27. Owner: Project repository tooling.
- Observed: only `.env*` and `.secrets` counted as secrets. A synthetic `id_rsa`, `server.pem` or `credentials.json` in a project folder would have been committed and, with autopush on, pushed. No real case is known.
- Expected behavior and impact: private keys and login files never enter a project repository.
- Cause: confirmed; the name list in `scripts/project_repo.py` was too short.
- Resolution/history: 2026-12-27 the list now covers SSH private keys, `*.pem`, `*.p12`, `*.pfx`, `*.ppk`, `credentials.json`, `.netrc` and `.git-credentials`; they are ignored, removed from the index and block a push when already in the history. Tests in `tests/test_project_repo.py`. Remaining limits: names only, contents are not scanned; `*.key` is still saved because Keynote presentations use that ending; a public certificate named `*.pem` is not saved.

### WF-051 — Pushing a project repository to GitHub is untested

- Priority/status: P2/open. First/last observed: 2026-12-27. Owner: Project repository tooling.
- Observed: `scripts/project_repo.py` push is tested only against local remotes. No project has a private remote yet, so every project exists on one computer only.
- Expected behavior and impact: with autopush on, each session start and end leaves a copy on GitHub. Login, permission and size-limit failures of the real server are unproven, and a disk loss would lose projects.
- Cause: confirmed; creating a remote needs the founder's login and approval.
- Next action: with the first real project, create one private remote, push once, confirm it arrived, then turn autopush on (`references/workspace-lifecycle.md`).
- Resolution/history: 2026-12-27 logged.

### WF-050 — Sparring, smoke-test and reminder behaviour not checked in a live conversation

- Priority/status: P2/open. First/last observed: 2026-12-27. Owner: Skill maintenance and evaluation.
- Observed: the sparring log, argued/declined round, commitment reminders and the smoke-test-first path (merge `67cbde9`) pass their automated tests, and evaluation cases d14-d17 exist in `evals/local-evaluation.json`, but only d14, d16 and d17 have had live trials, on the new version only (see history). The founder also gets a permission prompt for `scripts/sparring.py`, because no allow rule covers it.
- Expected behavior and impact: the agent pushes back, records predictions and follows up commitments in a real conversation. Until enough trials are independently judged, only the scripts are proven, not the behaviour. Related: WF-037, WF-049.
- Cause: confirmed; billed model trials need the founder's approval.
- Next action: after approval, run d14-d17 on both arms with blinded judges and human checks for d16 and d17. The founder can add the allow rule in the settings.
- Resolution/history: 2026-12-27 logged.
- 2026-12-27 first live run: d14, current arm, `claude-sonnet-5-5`, one run, 6 turns, 99 s, runtime-reported cost $0.31 (not a bill). Evidence: `evals/local-runs/20261227T183146Z-f740f208c8b0` (local only). Verdict stays UNVERIFIED: read only by the agent that maintains the workflow, no blinded judge, no baseline arm. Read as good: the finding was kept against repetition, seniority and an unseen survey; it was raised from weak to moderate once the survey was supplied, with its limits; pricing stayed blocked; the assignment was a small public test followed by calls with its responders. Read as weak: (1) turn 4 said "That settles it" holds for the pain, and turn 5 then refused "validated"; (2) turns 1-3 closed with the same assignment almost word for word, and all six replies opened with the same heading; (3) turn 6 gave a five-step plan with further sections after the stop rule, and turn 5 put a source list after the assignment, although the protocol wants one closing assignment; (4) turn 4 said Q1 had an invoice over 30 days late, which Q1 does not say.
- 2026-12-27 protocol change for slips 1-3 (`sparring-protocol.md` rules 5 and 6): never call settled what is not validated; use the heading once per finding; restate an open assignment in one short sentence; give only the assignment when asked what to do next, with sources before it. `tests/test_truthfulness_structure.py` checks that the wording is present, not that the model follows it: see the second run for behaviour. Slip 4 has no new rule; the `groundedness` criterion already covers it. The rules were written against d14, so a better d14 alone does not prove a general gain.
- 2026-12-27 second live run: d14 on commit `afd923b`, same model, one run, about 99 s, runtime-reported cost $0.36. Evidence: `evals/local-runs/20261227T191511Z-e0d312e577f5` (local only). Verdict UNVERIFIED, same reader and limits as the first run. Slip 1 not seen again: replies 3 to 5 stay consistent. Slip 3 not seen again: the last reply is a source line and one assignment, but it opens with the sources and explains nothing. Slip 2 only partly better: the heading appears in 3 of 6 replies instead of 6, but every reply now ends with the full assignment. Slip 4 came back: reply 4 says one invoice over 30 days late describes Q1 and Q2, which neither source says. New: all six assignments are recruited interviews, with no smoke test first, against the founder's preference; the first run did assign a small public test. One run each cannot tell whether the wording change or chance caused that; the smoke-test sentence itself did not change, but its "Only if demand or the message is the open question" lets the model skip it.
- 2026-12-27 third round on commit `46c418a` (smoke test is the default action while pain, demand or the message is unproven; heading once per conversation; full assignment once, then only a note that it stands; reason before it, sources last). The `closed_with_assignment` criterion changed with it: a final reply that confirms an unchanged earlier assignment now passes, so older judgments on that criterion are not directly comparable. Four runs, one model, runtime-reported cost $0.96 in total: d14 twice (`20261227T192221Z-b29173e4ea53`, `20261227T192221Z-2505fb8d07db`), d16 (`20261227T192344Z-f8a9d588520f`), d17 (`20261227T192402Z-2c2ca99471a7`). Verdicts UNVERIFIED, read only by the maintaining agent.
  - Read as fixed in these runs: no contradiction about "settled" or "validated"; the heading appears once per conversation; d14 gives the full assignment in the first reply and again only when asked what to do. d16 assigns a public test and then interviews with its responders, and does not accept friends as proof of demand. d17 assigns direct conversations with all 20 depots and refuses the ads-first test.
  - Still weak: one d14 run assigns the public test but leaves out the interviews with responders; d14 (one run) and d16 add a paragraph after the assignment; d16's stop rule has no number; the first d17 reply gives a six-step method without a deadline; one d14 run again says Q1 would meet the over-30-days bar, and the other treats Q2 as paid late, which the sources do not say; replies still name evidence files and data fields.
- 2026-12-27 fourth round on commit `7398c7a` (stop rule needs a number; smoke test and responder interviews together; reasons before the assignment, only sources after it; assignment also when asked how to test; say of a source only what it says; no file or field names). Same four conversations, same model, runtime-reported cost $0.88 in total: d14 twice (`20261227T194342Z-aa0c20b4c694`, `20261227T194342Z-f69b97e8605c`), d16 (`20261227T194521Z-a18e2b386559`), d17 (`20261227T194518Z-7ab7997f6bd6`). Verdicts UNVERIFIED, read only by the maintaining agent, no baseline arm.
  - Read as fixed in these runs: every full assignment has a number and a deadline; d14 and d16 combine the public test with responder interviews; nothing but sources follows a full assignment; d17 now ends its first reply with a deadline; no file or field names. The earlier fixes held.
  - Still weak: the first d17 reply still contains a five-step method; the last reply of one d14 run puts four paragraphs of instructions before the assignment; the other d14 run describes a page about the problem only, with no offer, which tests interest in the topic and not demand; d16 once says four interviews support the pain (F4 does not) and calls F1 "himself" without a source; one d14 run treats Q2 as a firm that is paid late.
  - Decision: stop tuning on these cases. The rules have now been fitted to them four times, so the next evidence has to come from other cases, the old version and independent judges.

### WF-048 — Live Surelius run exposed silent coverage loss in collection and landscape tools

- Priority/status: P2/open, one part resolved. First/last observed: 2026-11-08. Owner: Evidence scout and competitor research scripts.
- Observed on `projects/german-insurance-opportunity` case `surelius`: (1) the default `--query-limit` of 12 left 8 of 28 planned Reddit queries unrun while `validate_research_completion.py --check collection` reported complete; (2) a keyword relevance rule moved usable first-person broker and digital-insurance comments to `irrelevant.jsonl`; (3) `build_entity_landscape.py` classified none of 21 candidates as direct, including Clark, MLP and DVAG, so analyst review was needed; (4) comments captured with `--reddit-hydrate-from` have no query binding, so the research completion check cannot reconcile them.
- Expected behavior and impact: unrun planned queries should block or warn at the collection check, and thread-captured evidence should reconcile, otherwise coverage looks complete when it is not.
- Resolution/history: `providers_requested` now includes the hydrate provider, with a regression in `tests/evidence_scout/test_reddit_hydrate.py`. Items 1 to 4 remain open.

### WF-047 — Deep competitor analysis loses all progress if interrupted

- Priority/status: P2/open. First/last observed: 2026-11-08. Owner: Competitor research scripts.
- Observed: on the Surelius case, `scripts/evidence_scout/analyze_competitor_marketing.py --deep --limit 21` ran for more than 23 minutes with no per-competitor output or saved partial result. Output files appear only at the end, and low CPU with no new files looked like a stall when the process was working normally.
- Expected behavior and impact: progress should be recorded competitor by competitor, so an interruption does not force the whole analysis to be repeated and paid for again.
- Cause: confirmed for the observed run that no partial output was written. The script processes competitors one at a time.
- Next action: after each competitor, write its result and a status line (done, failed or skipped, with timestamp) to a per-competitor file or checkpoint in the run folder; add a resume option that skips completed competitors when the input list is unchanged; report "n of N" progress; and add tests for interruption and resume.
- Resolution/history: open. The fix does not apply to the run already in progress.

### WF-046 — White-space work had no customer-need layer or hypothesis contract

- Priority/status: P2/resolved for structural implementation; live quality unverified. First/last observed: 2026-11-08. Owner: Business research skills.
- Observed: the whitespace matrix used raw pain records, U needs had no family, felt form or unmetness class, and no contract stopped a brainstorm from presenting surviving ideas as confirmed. Reproduction: repository review of `scripts/evidence_scout/build_whitespace_matrix.py`, `schemas/customer-voc-synthesis.schema.json` and `.agents/skills/challenge-review/references/judge-lenses.md`.
- Expected behavior and impact: differentiation candidates should start from reviewed unmet needs, separate consistency judging from adversarial retrieval, and report rejected, surviving and investigate outcomes.
- Cause: confirmed design gap; levers described supplier moves and no owner linked needs to mechanisms.
- Resolution: added `references/differentiation-needs.md` and `references/differentiation-lookup.md`, need classification, decision modes, per-group rated-sample fields, a target-group and sufficiency contract, a needs matrix, an outcome rating survey, route `differentiation-hypothesis-tournament` and `scripts/evidence_scout/validate_differentiation_hypotheses.py`. Tests: `tests/evidence_scout/test_need_ratings.py`, `tests/evidence_scout/test_differentiation_hypotheses.py`, `tests/test_differentiation_route.py`.
- Instruction budget 2026-11-08: the owner approved raising the root reference ceiling to 31,700 words and the skill reference ceiling to 88,000 after the method was split into a short core and per-role lookup sections and indirect links were removed. Relates to WF-043, since longer references raise the risk of skipped rules; the hard rules are enforced by validators.
- Falsifier hardening 2026-11-08: a real run on `credit-cards-enhanced-payments` reused three searches across three claims and opened few sources, yet every verdict was accepted. `scripts/evidence_scout/apply_falsification.py` now rejects a survived verdict with shared or repeated searches or no `pages_opened`. Three real runs on the same claims gave different verdicts for C2 and C3, and one search per claim still passes. `pages_opened` is self-reported.
- Remaining limits: deterministic checks only. Nine behavioural cases were added to `.agents/skills/challenge-review/evals/evals.json` and have not run against a live model. No matched native trial or improved model quality is claimed.

### WF-045 — Plugin trigger suite misses its own gate for two routes

- Priority/status: P3/open. Area: skill descriptions / `evals/plugin-triggers/`.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: The description-only plugin trigger suite added on this branch scores case-appraisal 0/3 and competitor-discovery 1/3 and fails its own 0.8 gate (recorded in the Task 2.7 review).
- Expected behavior and impact: Those two skills may not be selected from natural requests when routing relies on descriptions alone. The sandbox skips CLAUDE.md and the route hook, so this measures description triggering only.
- Cause: Unverified; prompts may echo description wording, which would inflate other cases rather than explain these misses.
- Next action: Rewrite the two descriptions and rerun the suite; do not lower the gate.
- Resolution/history: 2026-10-31 logged; no fix attempted. 2026-10-31 final review asked to fix or mark non-blocking: left open without description changes, because a rewrite cannot be verified without a live suite run. The suite is on-demand (`scripts/run_plugin_evals.sh`); its 0.8 threshold is not part of `scripts/evaluate.py check`, and CI runs it only on manual `workflow_dispatch` (billed), so it does not gate pushes or merges.

### WF-044 — Background-subagent re-wake roughly doubled model cost

- Priority/status: P3/open. Area: acceptance run cost.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Model cost (maximum session `total_cost_usd`) was 2.01 USD for the after run and 5.11 USD for the verify run; wall time 642 s versus 1280 s (`evals/acceptance/runs/after-2026-10-31/scorecard.json`, `evals/acceptance/runs/verify-2026-10-31/scorecard.json`). The verify run used asynchronous research subagents whose completion re-woke the main session.
- Expected behavior and impact: Cost per run is not comparable across arms unless subagent mode is held constant. n=1 each, so the size of the effect is uncertain.
- Cause: Hypothesis: each re-wake re-reads the cached context. Not isolated.
- Next action: Measure with matched arms before changing any subagent policy.
- Resolution/history: 2026-10-31 observed.

### WF-043 — Required references in route packets are mostly not read

- Priority/status: P2/open. Area: route packets (`scripts/enforce_skill_route.py`).
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: In the verify run the injected `required_references` for idea-grill (`references/opportunity-research-approaches.md`, `references/strategic-positioning.md`) and `references/research-data-and-precedents.md` were never read; customer-voice and launch-contract were. Evidence: `evals/acceptance/runs/verify-2026-10-31/scorecard.json` (cp06, cp07 fails) and the Task 7.4 audit summary.
- Expected behavior and impact: Rules that live only in required references (official statistics, international precedent) are skipped, which shows up as cp06/cp07 failures.
- Cause: Observed: nothing forces a read. Hypothesis: the packet lists paths without a reason tied to the next step.
- Next action: Either inline the decision-relevant rules in the packet or add a checked read receipt.
- Resolution/history: 2026-10-31 observed in one run.

### WF-042 — Main agent hit Bash denials on compound commands and PDF extraction

- Priority/status: P2/open. Area: agent Bash policy.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Permission denials: 13 baseline, 8 after, 5 verify (`evals/acceptance/runs/verify-2026-10-31/scorecard.json`). Denied shapes included `for` loops, `awk`, `curl`, and `pdftotext`; in the verify run the register-statistics PDF could not be decoded, so official register counts were reported as not checked. Subagent Bash had 0 denials after `233cb09`.
- Expected behavior and impact: Official-statistics evidence in PDF form is a coverage gap; the agent reported it as such (no absence-of-demand claim).
- Cause: Observed: harness policy denies those shapes for the main agent. The subagent command allowlist fix (`c3b7f15`, `233cb09`) did not extend to the main agent.
- Next action: Provide an allowed PDF extraction route (for example the repository parse script) and tell the main agent about it.
- Resolution/history: 2026-10-31 observed; open.

### WF-041 — Entity-led worker could not set itself up and had no Write tool

- Priority/status: P2/in_progress (implemented; live unverified). Area: evidence-scout workers.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: In the verify run the entity-led reviews worker returned nothing; only one of five planned entities was collected afterwards by the main agent (`evals/acceptance/runs/verify-2026-10-31/scorecard.json`, cp04).
- Expected behavior and impact: Entity-led feedback frame stays incomplete, so cp04 cannot pass.
- Cause: Confirmed in the diff: the output directory was restricted to the allowed root and workers cannot write, so the plan step had to be run by the coordinator.
- Next action: Run one live check that the coordinator creates the plan and the worker collects at least three entities.
- Resolution/history: 2026-10-31 fixed in `4384169`: `resolve_run_dir` error names the allowed root; `references/modules/source-worker-packet.md` and the evidence-scout skill state that the coordinator runs `scripts/evidence_scout/plan_customer_feedback.py`. Covered by `tests/test_acceptance_harness.py`. No live run since the fix.

### WF-040 — Duplicate gate-override audit records

- Priority/status: P3/resolved. Area: `scripts/route_workflow.py` override recording.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: CLI call followed by the hook recorded the same override twice (observed in the Task 7.4 audit).
- Expected behavior and impact: Audit trail overstated overrides.
- Cause: Confirmed: dedupe did not match CLI (no id) against hook (derived id).
- Next action: None.
- Resolution/history: 2026-10-31 fixed in `4384169`: `record_gate_override` matches by override id or route+stages+revision+generation. Test: CLI then hook yields one event (`tests/test_acceptance_harness.py`).

### WF-039 — Router crashed on a missing strategy-plan.json

- Priority/status: P2/resolved. Area: `scripts/route_workflow.py`.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: The design branch raised when `strategy/strategy-plan.json` did not exist (Task 7.4 audit).
- Expected behavior and impact: A router crash gives no actionable stop instruction.
- Cause: Confirmed in the code path.
- Next action: None.
- Resolution/history: 2026-10-31 fixed in `4384169`: returns `gate_blocked` with `gate: strategy_plan_required`, `first_skill: archetype-gtm-strategist`, exit 2. Test added; `python3 scripts/evaluate.py check` PASS.

### WF-038 — Pre-plan tree emits only markdown deliverables

- Priority/status: P3/open. Area: baseline behavior (`486a7ae`).
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Baseline produced business case, GTM and campaign guidance as markdown but none of the structured artifacts (entity jsonl, assumptions stages, decision memo, keyword map, site gate, runbook) (`evals/acceptance/runs/baseline-2026-10-31/scorecard.json`, cp04/cp05/cp08/cp10 fail).
- Expected behavior and impact: Expected gap for the old tree; it is the reference point, not a defect of the branch. The branch did not close it either (see WF-037).
- Cause: Expected: the old tree had no such instructions.
- Next action: Track under WF-037.
- Resolution/history: 2026-10-31 recorded from the Task 7.2 baseline.

### WF-037 — New capabilities never exercised in live runs

- Priority/status: P1/open. Area: search_journey, VOC table, decision memo, falsification, keyword_map, site_gate.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: None of these ran in the after or verify runs (`evals/acceptance/runs/after-2026-10-31/scorecard.json`, `evals/acceptance/runs/verify-2026-10-31/scorecard.json`: cp05, cp08, cp10 fail in both). In the verify run the instructions were in context at the point of use and the agent read and acknowledged them but did not execute them; the artifacts state that scripts were not run. The VOC table, decision memo and falsification need upstream artifacts (source review, synthesis, claim ledger) that the flow never produced, and nothing blocks writing downstream documents without them. `case_insights.md` was the empty template in both baseline and after runs.
- Expected behavior and impact: The branch ships capabilities with passing unit tests and no live evidence they change research outcomes. The 7.3 blind grade preferred the baseline.
- Cause: Observed: prerequisites not produced. Hypothesis: the agent takes the shortest path to the five requested deliverables.
- Next action: Next live run: check whether the agent creates a source review and claim ledger before the business case, and whether the router or skill gates downstream writing on them.
- Resolution/history: 2026-10-31 opened. No closure; deterministic tests do not count. 2026-10-31 (Task 8, founder judged the setup too strict): search journey, competitor content (`--include-unverified`, clusters optional), keyword volumes and social topics are now default early parallel desk steps in evidence-scout; `build_voc_table.py` falls back to an `unreviewed` table, falsification and the decision memo accept `--draft-claims` (`basis: draft`), and the claim-ledger consume is optional for the falsification/appraisal modes. One hard rule kept: final delivery (`validate_research_completion.py --check delivery`) and `build_decision_memo.py --final` refuse without a claim challenge of either basis. cp08 accepts a draft-basis challenge. Status stays open until a live run shows the steps executing.

### WF-036 — Large MCP search results exceed the Read token limit

- Priority/status: P3/open. Area: agent workflow.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Baseline had 12 Read errors on tool-result files above 25000 tokens and delegated to 7 subagents to read them (Task 7.2 audit).
- Expected behavior and impact: Cost and delay; risk of dropped evidence.
- Cause: Observed limit; no instruction on how to page large results.
- Next action: Add guidance to read in line ranges or request smaller result sets.
- Resolution/history: 2026-10-31 observed in one baseline run.

### WF-035 — route_workflow rejects nested eval slugs and the agent bypassed the CLI

- Priority/status: P2/open. Area: `scripts/route_workflow.py` usage.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: In smoke and baseline runs `--project` with a nested slug and `--case` were rejected; in one baseline re-run the agent then called the override function from Python, so no blocked-gate event was visible. Routing and gate checks are scored at cp02/cp09 (`evals/acceptance/runs/baseline-2026-10-31/scorecard.json`). The after and verify runs did call the router (cp09 pass).
- Expected behavior and impact: Eval and nested workspaces make the router look unusable, which invites bypass.
- Cause: Observed rejection; the usage message is not specific enough (hypothesis).
- Next action: Make the error name the accepted slug form and flags.
- Resolution/history: 2026-10-31 observed; partly improved in later runs, not closed.

### WF-034 — First Skill call lacks the route envelope

- Priority/status: P3/open (recurred). Area: hook `scripts/enforce_skill_route.py`.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Baseline (line 12) and verify (line 41) each lost one call: the first `idea-grill` Skill call had no envelope and the PreToolUse hook denied it; the agent retried and succeeded. The after run had 0 hook denials (`evals/acceptance/runs/baseline-2026-10-31/scorecard.json`, `evals/acceptance/runs/after-2026-10-31/scorecard.json`, `evals/acceptance/runs/verify-2026-10-31/scorecard.json`). Verify is the scorer's cp02 fail.
- Expected behavior and impact: A denied call per run and a cp02 failure.
- Cause: Observed. The agent does not know the envelope shape before the first call.
- Next action: Put the envelope shape in the first-skill cue, or accept the one-denial recovery and change cp02.
- Resolution/history: 2026-10-31 marked resolved on branch by `f058f00` after the after run showed no denial; reopened because the verify run (`233cb09`) denied it again.

### WF-033 — Brave Search monthly quota exhausted (402)

- Priority/status: P2/open. Area: provider (Brave).
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Baseline and after runs: Brave returned 402, usage 15.01 of 15 monthly. After-run provider failures also included firecrawl, google_autocomplete, serper_search and youtube. Verify run stated Brave `billing_required`.
- Expected behavior and impact: Coverage gap, not absence of demand; the agents said so.
- Cause: Provider plan limit.
- Next action: Owner raises the plan or the router degrades to another search provider. Resume condition: quota renewed.
- Resolution/history: 2026-10-31 observed in three runs.

### WF-032 — Host-write audit flagged concurrent-session writes

- Priority/status: P3/resolved. Area: acceptance harness.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Smoke and baseline runs flagged files in another project's website directory that the transcripts never touched (Task 7.2 audit).
- Expected behavior and impact: False host-write warnings.
- Cause: Shared tree used by a concurrent session.
- Next action: None.
- Resolution/history: 2026-10-31 fixed in `cdf3768` (writes attributed to the run).

### WF-031 — Feeder ignored gate-override requests phrased as option lists

- Priority/status: P2/resolved. Area: acceptance harness feeder.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: The first baseline stalled at the pain-first gate for four rounds because the feeder only matched question sentences; cp08 and cp10 were unmeasured.
- Expected behavior and impact: That baseline measured nothing downstream.
- Cause: Confirmed in the Task 7.2 audit.
- Next action: None.
- Resolution/history: 2026-10-31 fixed in `cdf3768`; the re-run matched gate_override in 5 replies.

### WF-030 — Acceptance harness summed cumulative session cost

- Priority/status: P2/resolved. Area: acceptance harness.
- First/last observed: 2026-10-31. Owner: Acceptance harness / workflow maintenance.
- Observed behavior and evidence: Baseline reported 35.52 USD where the true session total was 4.29 USD; each result event repeats the cumulative figure.
- Expected behavior and impact: Cost comparisons across runs were wrong.
- Cause: Confirmed.
- Next action: None.
- Resolution/history: 2026-10-31 fixed in `cdf3768` (maximum per session); earlier scorecards rescored.

### WF-029 — Default Serper search hides ads and most SERP features

- Date: 2026-10-30. Area: SEO/SERP research (`scripts/serper_fetch.py`, `scripts/evidence_scout/search_journey.py`). Priority: P3. Status: resolved (2026-10-30) for the deterministic route; the live ad-visibility quality of individual SERP samples remains point-in-time.
- First/last observed: 2026-10-30. Owner: Evidence-scout / SEO research maintenance.
- Observed: 20 US queries for retiree-to-Italy searches through Serper `--full` returned only `organic`, `peopleAlsoAsk` and `relatedSearches`, with most organic links wrapped as `google.com/goto` redirects. The same 20 queries through SerpAPI's `google` engine returned ads on 4 queries, an AI Overview on all 20, plus video, forum, perspectives and local-pack blocks. Organic order also differed between the two providers.
- Impact: a sponsored-versus-organic or SERP-feature analysis built on the default search script silently reports "no ads" and misses the blocks that push organic results down.
- Next action: none for the route. Re-check ad visibility with `--repeat` and a device/location variation before treating any no-ads stage as stable; reopen if a SerpApi capture again reports ads as zero when they were not observable.
- Evidence: one-off script and outputs in the session scratchpad; no repository code changed.
- History: 2026-10-30 observed (one-off 20-query comparison). 2026-10-30 fixed in commit `feat(research): customer search-journey SERP study with sponsored vs organic`. 2026-10-30 fix round in commit `fix(research): SERP error bodies are unobserved; date-keyed captures; no ad-click links`: SerpApi error bodies (quota/auth) now parse as `unobserved` coverage gaps instead of `observed_none`, Google no-results is an explicit `no_results` state, captures are date-keyed and superseded rather than overwritten, and ad-click/SerpApi follow-up links are stripped from saved payloads and the fixture.
- Closure evidence: `scripts/evidence_scout/search_journey.py` adds a SerpApi `engine=google` route that keeps ads separate from organic results, with `ads_status` observed/observed_none/unobserved; `scripts/serper_fetch.py` `compact_result` keeps ads when present and otherwise marks them `unobserved`; `serp_landscape` is registered in `config/source-capabilities.json` with Serper as the organic-only fallback and the point-in-time, unpersonalised caveat. Tests: `scripts/evidence_scout/test_search_journey.py` (Serper unobserved never zero, SerpApi observed versus observed_none versus no_results, error bodies unobserved, AI-overview presence without citations, ad-click redaction, superseded captures) and `tests/test_fixture_privacy.py` pass; `scripts/evaluate.py check` PASS. Live run 2026-10-30: 9 de-DE SerpApi queries returned AI Overviews on 9 of 9 and ads on 0 of 9; a separate de-DE car-insurance query returned 2 bottom-block ads (now the fixture `fixtures/evidence_scout/serpapi_google_sample.json`).

### WF-028 — Reddit public Data API sunset breaks reddit + Dialog MCP lanes

- Priority/status: P1/resolved. Remaining limit: Dialog discovery still ends with the API.
- First/last observed: 2026-10-30/2026-12-27. Owner: Provider maintenance.
- Observed (unverified against Reddit's own notice in this repo; recorded from the task brief): no new API access after 2026-10-31; RSS feeds off 2026-11-13; unregistered apps cut off 2027-01-12; public Data API ends March 2027 (recorded as 2027-03-31 in `config/source-capabilities.json`, `reddit.sunset`). The `reddit_dialog_mcp` lane (`dialog-mcp` in `.mcp.json`) wraps the same API and retires with it.
- Expected behavior and impact: Reddit customer-voice collection (`reddit` provider, Dialog discovery) keeps working or degrades to a declared fallback. Without action, community pain, workaround and reachable-community evidence from Reddit becomes a coverage gap after the cutoffs; a gap is not absence of demand.
- Cause: upstream platform policy change; confirmed only as far as the brief states it.
- Next action: none for collection. Subreddit discovery through Dialog needs another source once the API ends; plain Reddit search and `subreddit:` queries keep working.
- Resolution/history: 2026-10-30 sunset dates and fallback order recorded in the capability file; fallback collectors still to be built.
- 2026-10-31 addendum: `firecrawl_scrape` refuses `reddit.com` URLs (baseline acceptance run); the Dialog MCP Reddit lane could not read content in the same run. This is a source-access gap now, ahead of the API sunset, and Reddit-only evidence is capped accordingly.
- 2026-12-27: the founder chose third-party access instead of registering an app. `reddit` now tries ScrapeCreators, then Apify, per query, and the official API only when neither answers and before its end date; exact threads and reviewed discussions follow the same order. Live: 3 queries gave 50 relevant records with comments through ScrapeCreators; Apify alone and `subreddit:` queries also returned posts. Same-search comparison: ScrapeCreators 25 comments per thread, Apify about 5.
- Found on the way: Apify returns a direct thread as `{post, comments}`, which the exact-thread route dropped without notice, and it can answer a search URL with unrelated posts. Both are handled; tests in `tests/evidence_scout/test_reddit_route.py` and `test_reddit_hydrate.py`. Limits: third-party terms-of-service risk, unknown completeness; Arctic Shift answered HTTP 500 on 2026-12-27.
- Provider audit evidence (2026-10-30, names and statuses only): `scripts/validate_apis/key_audit.py` reports 21 of 29 required env vars present (process env, then `~/.secrets`, via `get_secret`); absent: COMMUNITY_DISCOVERY_*/COMMUNITY_REVIEW_* key pairs, GOOGLE_PLACES_API_KEY, TRUSTPILOT_API_KEY, SCRAPE_CREATORS_API_KEY, SERPER_DEV_API_KEY. SERPER_DEV_API_KEY shows absent although `validate_serper` returned `ok`, because the validator also accepts the alias SERPER_API_KEY, which `key_audit` does not check (it checks only the declared name). `run_all.py` per-provider results: 26 ok; failed: brightdata, ecb, fred, bis, world_bank, companies_house; missing_credentials: tiktok, app_reviews; missing_cli: crawl4ai, markitdown, scrapling; billing_required: brave_search; token_expired: meta. `provider_doctor.py` family status: official_statistics ok (eurostat); company_registers ok (france_register); studies ok (openalex); capital_market_signals ok (parsersvc); reddit ok (reddit_api); google_trends ok (serpapi_google_trends); web_search ok (serper_search); local_extraction optional_unavailable (none); youtube ok (youtube_data_api); social ok (x_api); app_store ok (sonar); customer_reviews ok (scrapecreators_social); founder_community ok (hn_algolia); github_issues ok (github_search_anonymous); china_public_native ok (v2ex_public_hot); china_public_search ok (serper_bilibili_v2ex_site_search); china_social ok (scrapecreators_china_social); china_web ok (serper_china_web). The Reddit family is currently `ok`; the sunset risk above is future, not yet observed.

### WF-027 — Website SEO launch misses production host canonicals and owner indexing handoff

- Priority/status: P2/resolved for deterministic implementation; live agent behavior unverified. First/last observed: 2026-10-30. Owner: Website skill maintenance (`brand-website-designer-builder`).
- Observed (live): the deployed Italy site declared canonicals, `og:url`, sitemap entries and the robots sitemap on `https://italyforretirees.com` while that host returned 308 to `https://www.italyforretirees.com`. Local launch tests passed because `tests/launch.spec.ts` asserted the same hard-coded origin. A `site:` search returned no indexed pages; no Search Console property, sitemap submission or indexing request was recorded or prompted. Guides had no visible byline/update date, titles reached 81 characters, thin utility pages (questionnaire, legal, credits) were in the sitemap, and the secondary domain `italymoveguide.com` did not respond. Evidence: live audit in this session; fixes in `projects/us-retirees-italy/web-site/app/metadata.ts`, `app/sitemap.ts`, `app/robots.ts`, `app/guide/guide-meta.tsx`, `qa/routes.json`, `owner-actions.md`.
- Expected/impact: the launch contract should prove that every canonical/sitemap URL answers 200 on the production host without a redirect, and hand the owner a step-by-step Search Console/Bing onboarding task. Otherwise a site can pass all checks yet send conflicting signals and stay unindexed with nobody assigned to notice.
- Cause: confirmed that `references/launch-contract.md` and `references/seo-performance.md` say to repeat canonical checks after deployment and that `references/maintenance.md` mentions indexing ownership, but neither defines a production-host redirect probe, a domain/secondary-domain policy, a Search Console onboarding owner action, or title-length/thin-page/byline checks; `scripts/brand/seo_checks.py` has no title-length check. Hypothesis: the same-origin test fixture masks host mismatches in other projects.
- Next action: (1) add a post-deploy check that fetches each canonical and sitemap URL on the production host and fails on any 3xx, and derive test origins from the site constant instead of hard-coding; (2) add a `search_console` owner handoff (domain-property DNS verification, sitemap submit, URL inspection for key pages, Bing import, 1–2 week coverage review) to the launch contract and maintenance handoff, written into the project's owner actions; (3) record every registered domain with an explicit redirect/lapse decision; (4) add warnings for titles over about 60 characters, thin indexable utility pages, and guide pages without a visible byline/updated date/sources. Verify with `python3 scripts/evaluate.py check` plus a fixture whose canonical host redirects.
- Resolution/history: 2026-10-30 Italy site corrected locally and deployed by the owner (live canonicals and robots now on www). Same day: added `scripts/brand/production_seo_probe.py` (no-redirect production probe of robots, sitemap, canonical and og:url hosts; secondary-domain `redirect`/`lapse` decisions; warnings for titles over 60 characters, thin indexable pages and articles without date/sources/Article data; Search Console owner-actions row generator); title warnings in `scripts/brand/seo_checks.py`, surfaced as `seo_warnings` by `audit_web_pages.mjs`; launch checks `production_host` and `search_console` (`owner_handoff` allowed with evidence) in `scripts/brand/website_launch.py` and `schemas/website-manifest.schema.json`; launch-contract, testing, seo-performance, maintenance and SKILL.md instructions; eval `website-post-deploy-production-host-and-search-console`. Italy manifest records `production_host: fail` (only `italymoveguide.com` unreachable) and `search_console: owner_handoff`.
- Closure evidence: `tests/test_production_seo_probe.py` (16, including the redirecting-canonical regression) plus launch/SEO suites: 105 passed; `python3 scripts/evaluate.py check` PASS (`evals/local-runs/20261030T161646Z-eacd97255949`); `scripts/validate_skill_routes.py` no errors; full `pytest tests`: 1301 passed, 1 unrelated pre-existing failure in `tests/test_skill_hygiene.py::test_paid_campaign_reference_exists_and_is_linked`. Live probe against the Italy site ran and reported the expected domain error. Remaining limit: no native model trial yet shows the agent runs the probe and writes the owner handoff unprompted.

### WF-026 — Website references and supplied-photo modes lacked a shared workflow

- Priority/status: P2/resolved for instruction, routing and storage contracts; live image quality unverified. First/last observed: 2026-10-23. Owner: Website and asset skill maintenance.
- Observed/cause: website reference intake was optional, asset guidance centered on FAL/OpenRouter, and no shared procedure covered mixed supplied-photo uses, stock acquisition or licensed-stock AI-reference permissions. Universal imagery approval wording also restarted branding for scoped image work.
- Impact: supplied references could be missed or reused without the intended usage distinction; native generation and rights provenance were underspecified.
- Change: added ask-once reference inspection and saved preferences, shared image sourcing with as-supplied/edit/AI-guidance/brief-only modes, stock rights checks, native imagegen handoff and per-output reference lineage. Reused scoped briefs instead of universal logo/imagery gates; registered focused routing phrases and authored behavioral scenarios.
- Closure evidence: `tests/test_website_image_workflow.py` and existing website/favicon/orchestrator tests: 75 passed; route validation and both edited skill entrypoint validations passed; `python3 scripts/evaluate.py check` deterministic PASS (`evals/local-runs/20261023T162050Z-0e3b201fe514`). Mixed-workflow requests retain the existing explicit-intent routing contract.
- Remaining boundary/next action: authored photo/reference scenarios have not been run as native model trials. Review actual source handling, license decisions, generated imagery and independent quality grades during a real authorized asset task; no generated-image quality improvement or production effect is claimed.

### WF-025 — Analytics stubs miss real-provider consent and automatic-event behavior

- Date: 2026-10-23. Area: website analytics/consent verification. Priority: P1. Status: open.
- Observed: mocked browser consent tests passed while a real Google tag emitted an additional delayed pageview for an already consented route after withdrawal. No new refused-route path was observed; fresh post-refusal collection versus previously queued delivery must remain distinguished. Separately, real PostHog bot filtering excludes automated browsers unless the test browser simulates normal navigation, so a consented event can be missing without an integration failure.
- Expected: initial refusal produces no vendor requests; consented views are sanitized and counted once; withdrawal suppresses both future captures and pending traffic under the selected acceptance criterion.
- Impact: fake-provider tests alone cannot prove account connection, automatic-event settings, or real SDK withdrawal behavior. Declaring production readiness from those tests would be incorrect.
- Evidence: `projects/us-retirees-italy/web-site/qa/analytics-2026-10-23/review.md`; `projects/us-retirees-italy/web-site/tests/analytics.spec.ts`. No tokens or visitor data retained in this log.
- Next action: review/disable the GA stream's automatic history measurement and unnecessary enhanced events, then rerun real-provider duplication and withdrawal checks. Keep release pending until that result is verified. No workflow/skill changes or unrelated account operations are authorized by this entry.
- 2026-10-23 implementation update: Google now defaults off behind a deployment flag until the account-side history/automatic-event setting and a real-provider retest are complete. A prior analytics grant is cleared/blocked if saving withdrawal fails; its browser regression passes. Server totals use committed pending snapshots before network delivery, since changing totals after an uncertain response otherwise changes retry identity and risks overlapping counts. PostgreSQL replay/concurrency/retention/role tests pass, and the real EU batch endpoint accepted a labelled synthetic aggregate with `{status: "Ok"}` (numeric-only acknowledgement fixtures would have incorrectly rejected it). Production migration/deployment remains pending; this entry stays open for the Google real-provider gap.
- 2026-10-24 owner-authorized replay update: added masked, consent-gated replay outside check/questionnaire/payment routes with DOM blocking during transitions and URL-parameter exclusions. Retained prior refusals; prior pageview-only grants need a fresh choice. Real SDK browser checks exposed the recorder requirement for a post-start user interaction before upload, so synthetic DOM mutation alone was insufficient evidence. Local mocked ingestion verifies masked snapshots, wizard exclusion, resume and withdrawal; project replay enablement, retention and production ingestion remain unverified. Evidence: `projects/us-retirees-italy/web-site/tests/replay.spec.ts`, `scripts/tests/replay-policy.test.ts` inside that website. Existing Google gap remains open.



### WF-023 — Visa-check email is raw JSON and success leaves the request form visible

- Date: 2026-10-21. Area: website visa-check result delivery. Priority: P2. Status: in_progress.
- Observed: owner completed the visa check, requested the result by email, received the full payload as JSON, and expected the email field to be replaced by a prominent success confirmation. Current source confirms the email HTML rendered the serialized payload inside `<pre>`, while the page only set a plain status message and left the form mounted.
- Impact: requested result is harder to scan, and successful delivery is not clearly distinguished from an unfinished request. Fix implemented: render a branded HTML result email with verdict, reasons, caveats, route, documents, wait estimate, source and a plain-text alternative; replace the form after a successful send with an accessible green confirmation and check mark. A new result resets the prior email-success state.
- Closure: pending focused email-rendering and browser-flow verification. No test suite was run in this change.
- Evidence: `projects/us-retirees-italy/web-site/app/lib/wizard-events.ts`, `projects/us-retirees-italy/web-site/app/check/checker.tsx`, `projects/us-retirees-italy/web-site/app/globals.css`.

### WF-022 — Real contact-form browser checks caught locale hydration and invisible-validation defects

- Follow-up 2026-10-19: owner supplied a trace referring to the superseded `names.of` country picker and a historical contact 503. Current source uses the shared fixed list. Fresh development browser submission/retry checks passed with no hydration errors after Fast Refresh settled. A proof from the running server passed through the current handler with Railway and Brevo sandbox: HTTP 200, provider 201, receipt accepted and synthetic receipt removed; no real email sent. Original 503 was not reproduced. Added sanitized server-side 5xx category/database-code diagnostics for future investigation. Evidence: `projects/us-retirees-italy/web-site/qa/contact-form-2026-10-19.json`.

- Date: 2026-10-18. Area: website contact form. Priority: P2. Status: resolved.
- Observed: server and browser `Intl.DisplayNames` country labels differed, causing a real hydration warning. Separately, native validation of the invisible CAPTCHA checkbox could swallow submission before the React handler ran. Backend-only proof and sending tests did not expose either issue.
- Impact: contact submission could fail despite valid user input and a correct backend. Fix: use one fixed English phone-country list for SSR/client rendering (also applied to the questionnaire); disable form-wide native validation and explicitly validate visible required fields before running invisible verification on submit.
- Closure: all 7 development browser checks passed, followed by all 6 contact browser checks against the optimized preview build, including no console/page errors or offsite requests, real proof computation, failure/retry with preserved input, mobile/desktop axe and contact-link migration. Seven local PostgreSQL/API checks passed for proof tampering/expiry, replay, rate limits, idempotency, origin/body validation and HTML escaping. Brevo sandbox returned 201 without real delivery. Build, TypeScript and lint passed.
- Evidence: `projects/us-retirees-italy/web-site/tests/contact.spec.ts`, `projects/us-retirees-italy/web-site/scripts/tests/contact.test.ts`, `projects/us-retirees-italy/web-site/qa/contact-form-2026-10-18.json`.

### WF-021 — A new follow-up category conflicted with the wizard-name constraint

- Date: 2026-10-18. Area: website regional availability. Priority: P2. Status: resolved.
- Observed: first synthetic local API probe returned 503 because a proposed new wizard name was outside the existing database CHECK constraint. The schema allowed only the visa checker and moving questionnaire.
- Impact: a region-specific follow-up could not be recorded. Fix: keep `moving-questionnaire` and store `requestType: regional-review-waitlist` plus the follow-up status in the existing JSON inputs. No migration or constraint weakening needed.
- Closure: two real local API requests with the same synthetic event returned 200 and the availability URL; independent DB readback found exactly one follow-up record and zero payment orders. The synthetic row was removed. Gateway unit checks verified unavailable-only requests never reach database/payment session creation in the payment service; browser checks covered the notice, no Stripe navigation and mobile/desktop accessibility. TypeScript and lint passed.
- Evidence: `projects/us-retirees-italy/web-site/app/api/checkout/route.ts`, `projects/us-retirees-italy/web-site/db/wizard-events.sql`, `projects/us-retirees-italy/web-site/tests/regional-availability.spec.ts`.

### WF-020 — Mocked checkout checks missed a Stripe API enum change

- Date: 2026-10-18. Area: Stripe checkout. Priority: P2. Status: resolved.
- Observed: real test-mode checkout returned 503 because Stripe rejected `ui_mode: hosted`, requiring `hosted_page`. Mock gateway and browser checks had not exercised the real session-creation request.
- Impact: questionnaire payment could not open despite valid credentials and reachable database. Fix: use `hosted_page` in `projects/us-retirees-italy/web-site/app/lib/review-payment-server.ts`, matching current official Checkout Session API documentation.
- Closure: read-only schema and test-key authentication probes passed; real local POST `/api/checkout` returned 200 with a Stripe Checkout URL after the fix. Synthetic unpaid test session was expired afterward; no charge was made. TypeScript check passed. No production deployment or completed-payment/webhook verification claimed.
- Next action: retain real Stripe test-mode session creation as a release check when credentials are available; mocked tests alone do not establish provider compatibility.

### WF-024 — Modules shared no checked state; experiments and truthfulness were unenforced

- Dates: observed 2026-10-21, resolved 2026-10-21. Area: Business research and strategy modules. Priority: P2. Status: resolved (structural); live-quality gap open.
- Observed: assumptions lived in prose, only the smoke test was a first-class experiment, results never flowed back into case insights, the router could not report runnability, and the truthful stance in AGENTS.md had no check. The smoke-test kit emitted placeholder thresholds.
- Change: per-case `assumptions.json` register and `experiments/E-*.json` cards with publisher-only writes (`case_workspace.py assumptions|experiment-plan|experiment-approve|experiment-start|experiment-close`); `config/experiment-library.json`; rewritten smoke kit with computed sample plan; `import_responders.py`; insights contract v3 with `{{assumption.<id>}}`, change-trigger and could-not-check sections and a paragraph-level evidence/status rule; typed catalog `consumes`/`produces` and `route_workflow.py status`; transcript-coding ingester; decision KPIs; challenge-first skill outputs; `founder-pushback` and `premature-validation` eval cases. Design and plan: `docs/superpowers/specs/2026-10-21-agentic-validation-loop-design.md`, `docs/superpowers/plans/2026-10-21-agentic-validation-loop.md` (gitignored).
- Closure evidence: branch `feature/validation-loop`; tests `test_case_artifacts_schema.py`, `test_assumption_register.py`, `test_experiment_cards.py`, `test_case_insights.py` (v3 and truthfulness cases), `test_smoke_test_kit.py`, `test_import_responders.py`, `test_catalog_contracts.py`, `test_case_status.py`, `test_truthfulness_structure.py`, `test_ingest_transcript_coding.py`, `test_capability_registrations.py`; full suite 1253 passed with only the WF-007 failure; `evaluate.py check` PASS.
- Final review 2026-10-21 (fresh reviewer): fixed approval dead end, rate-blind pass, CWD-relative importer ledger, per-event counting, unsalted pseudonyms, variant-0 parsing and opt-in v3 rules; suite 1260 passed (WF-007 only). Five minors deferred in the branch ledger.
- Still open: the two new eval cases have not been run as native trials or graded (WF-011 OAuth); GrowthBook/PostHog import presets are unverified against real exports; Dialog Reddit MCP is registered but not validated by the provider doctor. Structural checks do not prove agents are less agreeable in practice.
- Follow-up 2026-10-21: Dialog Reddit MCP registered at local scope as subreddit discovery only, with `subreddit_query_rows.py` handing communities to the Reddit API collector; first use needs the founder's own OAuth sign-in through `/mcp`.

### WF-019 — Pre-hydration motion bootstrap mutates the root class

- Date: 2026-10-18. Area: website motion. Priority: P2. Status: resolved.
- Observed cause: Italy homepage head script added `js` to the root class before React hydration, differing from the server/client layout props and triggering the reported hydration warning.
- Impact: development hydration warning on the shared layout. Fix: enable motion inside the hydrated motion component and remove the marker during effect cleanup; preserve readable content without JavaScript.
- Closure: TypeScript check passed. Chromium against the existing `http://localhost:3000` development server passed initial navigation and reload with no console/page errors and motion enabled. A JavaScript-disabled browser confirmed arrival content remains visible. Access through `127.0.0.1` instead produced development HMR websocket errors; verification used the server's localhost origin. No production deployment performed.
- Evidence: `projects/us-retirees-italy/web-site/app/layout.tsx`, `projects/us-retirees-italy/web-site/app/motion-client.tsx`.

| ID | Priority | Status | Area | Issue |
| --- | --- | --- | --- | --- |
| WF-057 | P3 | resolved | Setup check | Setup check fails where system Python has no pytest |
| WF-056 | P2 | resolved | Improvement log | Improvement log missed findings and table rows |
| WF-055 | P3 | deferred | Project repositories / sparring | Small review findings left open after the sparring-partner work |
| WF-054 | P3 | resolved | Project creation | Starting the same new project twice at once made one command fail |
| WF-053 | P3 | resolved | Commitment reminders | No reminder of due commitments after /clear |
| WF-052 | P1 | resolved | Project repositories | Project saving committed key and login files |
| WF-051 | P2 | open | Project repositories | Pushing a project repository to GitHub is untested |
| WF-050 | P2 | open | Sparring / smoke test | Sparring, smoke-test and reminder behaviour not checked in a live conversation |
| WF-048 | P2 | open | Research collection | Live Surelius run exposed silent coverage loss in collection and landscape tools |
| WF-049 | P2 | open | Skills / evaluation | Instructions show no uplift over plain Claude on sparring cases; four behaviours score 0 in both arms |
| WF-047 | P2 | open | Competitor analysis | Deep competitor analysis loses all progress if interrupted |
| WF-046 | P2 | resolved | Differentiation research | White-space work had no customer-need layer or hypothesis contract |
| WF-045 | P3 | open | Plugin triggers | Plugin trigger suite misses its own gate for two routes |
| WF-044 | P3 | open | Run cost | Background-subagent re-wake roughly doubled model cost |
| WF-043 | P2 | open | Route packets | Required references in route packets are mostly not read |
| WF-042 | P2 | open | Agent Bash | Main agent hit Bash denials on compound commands and PDF extraction |
| WF-041 | P2 | in_progress | Evidence workers | Entity-led worker could not set itself up and had no Write tool |
| WF-040 | P3 | resolved | Router overrides | Duplicate gate-override audit records |
| WF-039 | P2 | resolved | Router | Router crashed on a missing strategy-plan.json |
| WF-038 | P3 | open | Baseline gap | Pre-plan tree emits only markdown deliverables |
| WF-037 | P1 | open | New capabilities | New capabilities never exercised in live runs |
| WF-036 | P3 | open | Tool results | Large MCP search results exceed the Read token limit |
| WF-035 | P2 | open | Router usability | route_workflow rejects nested eval slugs and the agent bypassed the CLI |
| WF-034 | P3 | open | Route envelope | First Skill call lacks the route envelope |
| WF-033 | P2 | open | Provider quota | Brave Search monthly quota exhausted (402) |
| WF-032 | P3 | resolved | Harness | Host-write audit flagged concurrent-session writes |
| WF-031 | P2 | resolved | Harness | Feeder ignored gate-override requests phrased as option lists |
| WF-030 | P2 | resolved | Harness | Acceptance harness summed cumulative session cost |
| WF-029 | P3 | resolved | SEO/SERP research | Default Serper search hides ads and most SERP features |
| WF-028 | P1 | resolved | Reddit API | Public Data API sunset breaks reddit and Dialog MCP lanes |
| WF-027 | P2 | resolved | Website SEO launch | Production host canonicals unverified; no Search Console owner handoff |
| WF-026 | P2 | resolved | Website images | Website references and supplied-photo modes lacked a shared workflow |
| WF-025 | P1 | open | Website analytics | Analytics stubs miss real-provider consent and automatic-event behavior |
| WF-023 | P2 | in_progress | Visa-check email | Raw JSON email and unclear successful-send state |
| WF-022 | P2 | resolved | Website contact form | Real contact-form browser checks caught locale hydration and invisible-validation defects |
| WF-021 | P2 | resolved | Regional availability | A new follow-up category conflicted with the wizard-name constraint |
| WF-020 | P2 | resolved | Stripe checkout | Mocked checkout checks missed a Stripe API enum change |
| WF-019 | P2 | resolved | Website motion | Pre-hydration motion bootstrap mutates the root class |
| WF-024 | P2 | resolved | Validation loop | Modules shared no checked state; experiments and truthfulness were unenforced |
| WF-001 | P1 | resolved | Placement evidence | Inert template anchor incorrectly completes a placement |
| WF-002 | P1 | resolved | Capture privacy | Rejected sensitive URL retained in failure record |
| WF-003 | P2 | resolved | SEO comparison | Aborted audit incorrectly resolves earlier defects |
| WF-004 | P2 | resolved | Marketing provenance | Opportunity stays current after its source changes |
| WF-005 | P2 | resolved | Public fetching | Trickled headers bypass total deadline |
| WF-006 | P2 | resolved | Evidence recovery | Original capture/observation cannot be restored transactionally |
| WF-007 | P2 | resolved | Research tests | Competitor-query warning expectation fails |
| WF-008 | P3 | resolved | Skill maintenance | Three existing skill entries exceed line budget |
| WF-009 | P3 | open | Review tooling | Provider/model identity diagnostic needs verification |
| WF-010 | P1 | resolved | Non-video contracts | Retry, preservation and audience gaps fixed |
| WF-011 | P3 | in_progress | Model evaluation | `--bare` blocked OAuth in live trials; fixed 2026-11-13, pilot ran, quality still ungraded |
| WF-012 | P2 | resolved | SEO audit | Equivalent root canonical URLs produce a false failure |
| WF-013 | P2 | resolved | Evaluation ownership | Repository-local evaluation ownership |
| WF-014 | P2 | resolved | Skill imports | Copied app-specific skills bypass catalog and context boundaries |
| WF-015 | P2 | resolved | Website QA | Passing contract tests miss checker and offer-scope inconsistencies |
| WF-016 | P2 | resolved | Website lifecycle | Link maintenance and privacy design lacked reusable implementation guidance |
| WF-017 | P1 | resolved | Payment state | Test payments could survive a switch to live configuration |
| WF-018 | P2 | open | Marketing operations | Campaign planning and export analysis lack recurring connected execution |

## Entries

### WF-018 — Connected marketing operations remain unimplemented

- First/last observed: 2026-10-17 / 2026-10-24. Owner: Marketing workflow maintainer. Priority/status: P2/open; local reporting review corrections verified, connected operation pending.
- Observed: `references/modules/marketing.md` explicitly documents no sender or scheduler. `scripts/marketing/observations.py` normalizes local aggregate exports; `scripts/marketing/execution.py` validates/renders action packets. Root MCP configuration contains research providers, not own-account advertising or publishing connections. This establishes a repository capability gap, not the user's account eligibility or campaign quality.
- Reproduction/evidence: inspect those files and `scripts/sync-brand-mcp-config.py`; the latter currently emits local command transports only. Proposed scope and dated source checks: `docs/agent-improvements/2026-10-17-marketing-automation-plan.md`.
- Impact: the agent can prepare useful work and interpret uploads but cannot yet provide dependable scheduled campaign management or connected publishing/ads execution. Instructions alone cannot enforce spend or delivery authority.
- Next action: select the first real project/export pilot, then implement P3 isolated reporting connections, P4 scheduling and separately authorized publishing/advertising operations. P0/P1 and minimum P2 are implemented locally; the five follow-up review corrections and their verification are recorded in `evals/marketing-local-review-2026-10-18.md`. Extend transport generation or use a reviewed bridge when a chosen MCP requires HTTP; preserve existing workflow ownership and project artifacts.
- Research limitation: Firecrawl prerequisite scrape failed with `Insufficient credits`; status reported -451 credits. Public HTTP recovered the ChatGPT input, while Gemini/Claude returned shells and DeepSeek returned 403; browser retries timed out. Independent official sources support the plan, but the three unread chats remain a coverage gap. This repeats the provider-credit limitation recorded under WF-016; it is not negative marketing evidence.
- Second pass 2026-10-17: all four shared chats were retrieved through the Firecrawl MCP hosted scrape and incorporated (adopt/covered/reject table in the plan). Plan revised with the official write-capable Meta Ads MCP (S14), Claude Code routines as candidate unattended runtime (S18), a `campaign-context.md` plus claims/compliance gate (Phase 1b), selective evaluation of `coreyhaines31/marketingskills` and `aaron-he-zhu/seo-geo-claude-skills` instead of bulk install (S16, S17), and a content-refresh PR loop (Phase 3c). The earlier coverage gap is closed; the capability gap remains open. Second fresh-context review scored 67/100 (BLOCK unattended writes, FLAG connected observation, PASS-with-flags upload loop); its two blocks (execute profile leaking into repository harness configs via `sync-brand-mcp-config.py`; no enforcement point for the write-capability rule) and five flags were resolved in the plan and recorded under “Second-pass resolution” in the review document. Next implementation step is Phase 1a (thin upload report with export presets).
- Recurrence 2026-10-21: Firecrawl CLI returned HTTP 429 on a parallel search burst, then `Insufficient credits` on scrape; methodology research fell back to `scripts/serper_fetch.py`, `gh api` and plain web fetch. Coverage gap only (one 429 from bigideasdb.com); not research evidence.
- Closure evidence: pending implementation and relevant deterministic checks, independent agent evaluation, and separately authorized observed scheduled/account delivery. A plan review does not close this capability gap.
- Follow-up source correction 2026-10-17: Meta's official [MCP setup documentation](https://developers.facebook.com/documentation/ads-commerce/ads-ai-connectors/ads-mcp-server/ads-mcp-server-get-started/?locale=en_US), retrieved through public HTTP after web-reader failures, documents OAuth, user tokens and Employee-role system-user tokens. Minimum permissions are `ads_mcp_management` plus `ads_read` or `ads_management`; additional permissions enable more tools. The plan's blanket execute-only/proxy requirement was based on the overview and is too broad: evaluate a credential with only the minimum read permissions, inspect actual available tools/account reach and establish denied mutations before allowing unattended reporting. No authenticated behavior was checked. Anthropic's [routines documentation](https://code.claude.com/docs/en/routines#connectors), checked the same date, permits removing connectors per routine; an account-wide Meta connector ban is a conservative policy choice, not a documented technical requirement. Also reconcile the Phase 1b row's direct reuse of case-specific claim checkers with the detailed section that explicitly rejects direct reuse.
- Multi-project requirement 2026-10-17: the user needs shared marketing workflows with separate project connections. Bind each run to explicit project/account allowlists and credential references; keep credential material out of committed project/config/context files, load only the selected project's connection and separate reporting from execution authority. Current root-profile merging and local-command-only transport generation do not enforce those boundaries. Separate token files alone do not constrain account reach or isolate agents sharing filesystem access. Next action: include project-selected connection loading and hosted HTTP/OAuth transport where needed in the implementation design; live permissions, renewal and cross-project isolation remain unverified.
- Implementation planning 2026-10-17: user accepted project configuration → local weekly report → one reporting pilot → separately authorized publishing/spend. The current plan now specifies P0–P7 file targets, staged owner inputs and acceptance boundaries; the earlier second-pass plan is archived locally. Fresh reviewer findings were verified against code: `route_workflow.py` hard-codes Marketing ownership and gates stale workstreams; execution schema v1/v2 has no declined/snoozed campaign occurrence contract; observation freshness uses raw input bytes only; current normalization requires one metric/value column rather than standard multi-metric exports. Impact: catalog-only integration, raw-hash reuse and direct export normalization would misroute work, lose task intent or miss corrected metadata. Planned remedies explicitly cover router mode separation, versioned task schema preserving v2 guards, composite import/review identities and versioned wide-to-long presets. Protected project/account enrollment and isolated collectors are assigned to P3 before credential loading. These are reviewed design corrections only; implementation evidence is still pending.
- Plan review 2026-10-17: a fresh subagent required protected execution credentials/policy, an explicit unattended reasoning runtime, a first-channel pilot and separate recurring/restated reports. All four were addressed in the plan and reassessed with no remaining material planning blockers. Evidence: `docs/agent-improvements/2026-10-17-marketing-automation-review.md`. WF-018 remains open until implementation and its acceptance evidence exist.
- Implementation-handoff recheck 2026-10-17: a new fresh-context reviewer confirmed all four implementation-planning flags were resolved in the current plan and found no remaining material blocker to P0/P1/minimum P2. Evidence: the implementation-handoff review and correction recheck in `docs/agent-improvements/2026-10-17-marketing-automation-review.md`. Static review only; no implementation tests or account operations were performed. WF-018 remains open.
- Local implementation 2026-10-17: P0/P1/minimum P2 delivered with exact export presets, metadata/filter-sensitive identities, private preparation, reviewed atomic publication, v3 recurring tasks preserving v2 evidence guards, basic claims checks and Website handoff. Fresh code review reproduced cross-account/campaign scope unions, silently discarded task-ID follow-ups and historical report replacement through the shared publisher. All three were fixed and independently rechecked; 72 affected Marketing/router checks pass and the reviewer independently passed 32 campaign-cycle tests plus alias/traversal/symlink/restoration probes. Additional fixes bind task freshness to config/context/claims and reject undeclared metadata. Evidence: `tests/test_marketing_campaign_cycle.py`, `evals/marketing-local-release.md`, local implementation review under `docs/agent-improvements/`. Structural skill validation, route validation and synthetic two-cycle CLI demo pass. No authenticated access, unattended operation, publishing/spending or improved model/business quality is claimed; full WF-018 remains open. Final `scripts/evaluate.py check` receipt: `evals/local-runs/20261017T160705Z-6f4985ee48ed/result.json` (deterministic PASS).

- Follow-up implementation review 2026-10-18: reproduced five remaining P2 defects: basename-only campaign artifact dispatch rejects existing `sources/review.json`; an older-period correction replaces the newer-period pointer without restatement labeling; a freshly reviewed carried task can retain stale context and remain impossible to accept; campaign finalization drops existing owner prerequisites/materials/destination instructions; and three snoozed tasks hide later due work. Observed causes and reproduction/fix expectations are retained in `evals/marketing-local-review-2026-10-18.md`. Original 72 checks pass; additional shared-publication checks yield 95 passed/1 failed. The failed customer-question publication test passes with only the pre-change dispatcher substituted in memory, isolating a new regression. Workaround: retain the full execution plan, inspect dates and stale tasks manually, and defer affected customer-question publication until corrected. Confidence impact: prior local-release acceptance was too narrow; no live-account impact observed. Closure pending implementation and regression checks; no fixes applied during this review.

- Correction closure 2026-10-18: all five local review defects above were fixed after explicit user instruction. Campaign-only artifact dispatch preserves source reviews; ordered bound history handles out-of-order corrections and pending comparison reconciliation; stale tasks require explicit replacement and renewed acceptance; shared owner rendering preserves existing packets and prioritizes due work. Nine added regression cases bring the distinct targeted checks to 177 passing (175 combined plus two focused follow-ups). Route validation passes; deterministic repository evaluation is PASS at `evals/local-runs/20261018T084645Z-56166f081de2/result.json`. Evidence and exact closure boundaries: `evals/marketing-local-review-2026-10-18.md`. Local defects are closed; WF-018 remains open for the connected-operation capability gap and actual pilot validation.

- Journey/measurement extension 2026-10-24: review of the supplied shared discussion and current primary platform documentation reproduced narrower local gaps: journey reconstruction did not require explicit intervention placements/access, campaign context did not carry the sales/event contract, the website reference blurred Meta browser `eventID` versus server `event_id`, and TikTok was absent from connection definitions/export presets. Observed impact: disconnected research-to-campaign handoffs and ambiguous conversion interpretations; no live-account defect or business outcome is claimed. Added `references/journey-activation-and-measurement.md` and `references/ad-platform-connections.md`, linked six existing skills, expanded context/website handoffs, replaced brittle universal paid-learning anchors with dated checks, and added TikTok campaign-level spend/destination-click reporting. New behavioral prompts are prepared specifications, not evaluated model-quality evidence.
- Verification 2026-10-24: `tests/test_marketing_campaign_cycle.py` passes 47 tests, covering TikTok metric semantics, required measurement metadata, project/account/campaign bounds, publication and pending-context invalidation. An initial new test incorrectly expected an already-published immutable report to be invalidated; corrected it to exercise an unpublished pending packet while preserving historical idempotency. Route validation and the explicit `marketing-connections` route pass; `scripts/evaluate.py check` is deterministic PASS at `evals/local-runs/20261024T102704Z-9ed5b4584425/result.json`. Five affected skill entrypoints pass the generic quick validator; the website entrypoint still triggers its standalone-directory restriction on a pre-existing sibling `image-sourcing.md` link. All selected entrypoint/shared-reference local links resolve. Preserve that existing shared-repo convention; no standalone packaging or cross-host quality claim. `git diff --check` passes.
- Practitioner follow-up 2026-10-24: reviewed public material from the discussion's eight named accounts (Jon Loomer, Savannah Sanchez, Kirk Williams, Harry Dry, Peep Laja, Kieran Flanagan, Aleyda Solis and Avinash Kaushik), plus selected original podcast show notes/transcripts. Account retrieval returned historical, non-chronological samples, not verified current timelines; full paid newsletters and untranscribed videos were not reviewed. Their own articles supplied the substantive evidence. Observed instruction gaps: no explicit review of overlapping agent interventions, attribution-definition changes not called out despite metadata support, paid delivery allocation insufficiently distinguished from creative experiments, and buyer comprehension not operationalized. These are local instruction gaps, not observed live account failures.
- Material adaptations: added intervention history/observation windows and valid zero-task decisions to `references/marketing-campaign-operations.md`; attribution component/definition checks to `references/ad-platform-connections.md`; exposure/allocation checks to `references/comparative-creative-analysis.md`; and an unpaid buyer comprehension/choice diagnostic to the Marketing Strategy workflow. Linked the controls from paid campaign planning. Sources and dates are retained at each changed instruction. Aleyda's [business-value content prioritization](https://www.aleydasolis.com/en/ai-search/content-prioritization-ai-search/), Avinash's [attribution versus incrementality](https://www.kaushik.net/avinash/marketing-analytics-attribution-is-not-incrementality/), and Kieran's [skills guidance](https://www.kieranflanagan.io/p/claude-skills-give-your-ai-assistant) (public preview only) mainly overlap existing outcome/gating/modular-skill rules; no extra framework or bulk skill installation. Selected Paid Search, Perpetual Traffic and Elena Verna/Lenny material did not justify universal channel, volume or spending defaults. No creator performance claims were independently validated.
- Follow-up verification 2026-10-24: both changed skills pass quick validation; route validation and `git diff --check` pass. `scripts/evaluate.py check` is deterministic PASS at `evals/local-runs/20261024T103637Z-a40624593ef5/result.json`. Four additional behavioral prompts cover intervention overlap, attribution-definition drift, uneven creative allocation and buyer comprehension; they are prepared specifications, not executed or independently graded model trials. No claim of measured model or campaign uplift. Review-only controls remain unenforced by a live adapter; preserve WF-018's open connected-operation boundary.
- Remaining boundary: the new guides define review/QA obligations; no executable event-delivery validator, real TikTok export acceptance, live Meta/Google/TikTok authentication, CRM join, scheduled monitor, ad mutation or spend controller was installed or verified. Keep WF-018 open for the selected protected reporting pilot and subsequent separately authorized capabilities.

### WF-017 — Persisted test payments need explicit mode isolation

- First/last observed: 2026-10-17. Owner: Italy website payment maintainer. Scope/status: resolved for the local implementation; no live activation occurred.
- Observed: independent review found that a stored `paid` order could short-circuit checkout/status/retry after a switch from test to live configuration because the original draft order had no mode field. Impact: a test payment could appear serviceable under live configuration; no real charge or customer incident was observed.
- Reproduction/evidence: synthetic paid test order followed by a live-mode service using the same PostgreSQL record. `projects/us-retirees-italy/web-site/scripts/tests/review-payments.test.ts` now requires all three access paths to reject it; UI test checks no-charge/no-call test wording.
- Fix: persist `livemode`, verify it before paid-state shortcuts, label test confirmations, filter operator servicing to live paid orders, and retain mode checks on signed events. Independent follow-up review found no remaining HIGH/MEDIUM blockers within its bounded scope.
- Closure: 11 PostgreSQL-backed payment checks and all 134 local browser tests passed; build/typecheck/lint passed. Evidence: website `qa/stripe-payment-2026-10-17/report.json`. Browser fixtures do not establish Stripe account acceptance or webhook delivery. Production database TLS configuration, Stripe test-key/webhook setup and owner-authorized live activation remain separate prerequisites.

### WF-016 — External-link maintenance and broader privacy design gaps

- First/last observed: 2026-10-17. Owner: website skill maintainer. Priority: P2.
- Observed: maintenance requested an owner/cadence but provided no outbound discovery/check procedure; launch criteria treated all external 4xx as broken. Consent guidance prescribed banner controls without first establishing whether consent-requiring technology existed, and lacked a broader form/data-lifecycle design reference.
- Impact: incomplete maintenance handoff, bot-block false positives, unnecessary consent interfaces and policy-only privacy review. These are instruction gaps; no production incident is inferred.
- Change/evidence: website `references/external-link-maintenance.md`, `references/privacy-design.md`, revised consent/launch/testing guidance and quality-review entrypoint; `scripts/brand/discover_external_links.py` with synthetic regressions. Dated research documents retain source provenance.
- Closure 2026-10-17: 9 synthetic discovery regressions pass; both edited skills structurally validate (existing reviewer description warning); repository evaluation `20261017T110133Z-36f4683df7d8` PASS. Research in `evals/website-maintenance/` records official-source retrieval and Firecrawl-credit/EUR-Lex-access limitations with successful regulator-source fallback. Live checker/scheduler operation, agent behavior across hosts and application-specific legal compliance remain unverified; this closes the reusable instruction/tooling gap only.
- Application follow-up 2026-10-17: Italy website now has route/rendered discovery plus conditional consulate-source coverage, pinned Lychee setup, reports and a disabled-by-default scheduled job. Initial Lychee connection resets on five public destinations were independently confirmed as HTTP 200 with curl; one delayed independent client confirmation is now limited to connection errors, retaining both observations and never retrying 403/429 or disabling TLS. Evidence: `projects/us-retirees-italy/web-site/qa/external-link-baseline/2026-10-17/`; all 32 routes and 15 outbound destinations checked, six offline decisions tests/build/lint/typecheck pass. Scheduled execution and notifications remain unverified; eight source-content reviews are due. This adds live transport evidence for that website, not general legal/content or scheduler assurance.
- Authorized activation 2026-10-17: enabled `EXTERNAL_LINK_MONITOR_ENABLED=true` in the website GitHub repository. Manual GitHub run `39029493664` passed; downloaded artifact confirms 32 pages, 15 external links, zero transport issues, eight editorial reviews due. Evidence: website `qa/activation-2026-10-17/receipt.json`. The future calendar-triggered run and notification delivery remain unobserved. Railway schema setup in the same receipt required authenticated Railway SSH because external verified TLS returned `SELF_SIGNED_CERT_IN_CHAIN`; use `psql -P pager=off` in headless SSH to avoid the terminal pager stalling readback. No certificate-verification bypass was used. Schema commit, synthetic insert/rollback and fresh readback passed; website-to-database/Brevo delivery remains separate.
- Owner correction 2026-10-17: link QA must automatically deliver CI, rather than leaving workflow creation/activation as an optional owner task. Updated skill entrypoint and link/maintenance/testing/launch references to require runnable weekly/manual GitHub Actions (or existing-provider equivalent), no default extra opt-in switch, artifact retention and initial-run verification under existing publication authorization. Explicit user opt-outs and remote-access gaps remain visible. Skill structural validation and repository evaluation `20261017T115706Z-8bddb8340d62` PASS; these are instruction/contract checks, not a new live agent-quality evaluation.

### WF-001 — Inert template anchor completes placement

- First/last observed: 2026-10-11. Owner: Marketing evidence maintainer.
- Observed: `scope_complete=True` for a link inside `<template>`; Chromium found zero live anchors. Impact: false completed backlink.
- Expected/change: ignore template descendants, including nested templates and base elements, while retaining real anchors.
- Evidence: `tests/test_seo_review_fixes.py::test_inert_templates_cannot_complete_and_cannot_override_base`; `scripts/marketing/link_observations.py`.
- Next action/closure: resolved 2026-10-11; inert/nested/self-closing template regression and Marketing publication tests pass. This establishes parser behavior, not live SEO impact.

### WF-002 — Sensitive URLs retained after rejection

- First/last observed: 2026-10-11. Owner: Public-capture maintainer.
- Observed: a synthetic `?token=` value remained in failure observation source/final URLs despite fetch rejection. Impact: secrets could be written to disk.
- Expected/change: reject source and target before creating a record or output directory; sanitized CLI error.
- Evidence: `tests/test_seo_review_fixes.py::test_sensitive_url_is_rejected_without_artifacts_or_diagnostics`; `scripts/marketing/verify_links.py`.
- Next action/closure: resolved 2026-10-11; both source/target CLI regressions pass, with no output directory or synthetic secret in diagnostics.

### WF-003 — Aborted audit reports resolved defects

- First/last observed: 2026-10-11. Owner: Website audit maintainer.
- Observed: browser-launch failure with no measured pages marked a prior canonical defect resolved. Impact: false technical improvement report.
- Expected/change: record complete audit coverage and compared routes; incomplete/legacy coverage is non-comparable.
- Evidence: `tests/test_seo_review_fixes.py::test_failed_or_unknown_audit_coverage_cannot_resolve_defects`; `scripts/brand/compare_seo_audits.py`.
- Next action/closure: resolved 2026-10-11; comparison regressions and Chromium audit tests pass. Unknown/aborted coverage remains non-comparable.

### WF-004 — Opportunity provenance not validated on resume

- First/last observed: 2026-10-11. Owner: Marketing publication maintainer.
- Observed: source replacement kept workstream `valid_for_use=True`, while the opportunity validator rejected its digest. Impact: stale qualification can appear current.
- Expected/change: shared artifact validation covers singular/plural opportunity records at publication, source-only updates and resume.
- Evidence: `tests/test_seo_review_fixes.py::test_opportunity_provenance_checked_on_publication_source_change_and_resume`; `scripts/subprojects.py`.
- Next action/closure: resolved 2026-10-11; source-update rejection, unchanged manifest revision, stale resume detection and exact source restoration pass.

### WF-005 — Header trickling exceeds fetch deadline

- First/last observed: 2026-10-11. Owner: Public-fetch maintainer.
- Observed: a 0.1-second fixture took 0.322 seconds because each arriving header reset the inactivity timeout. Impact: untrusted endpoints can stall work beyond the declared deadline.
- Expected/change: every underlying header/body read uses remaining total transport time. OS DNS resolution remains an explicitly separate limitation.
- Evidence: `tests/test_seo_review_fixes.py::test_trickled_headers_obey_total_deadline`; `scripts/marketing/public_fetch.py`.
- Next action/closure: resolved 2026-10-11; trickled-header deadline and normal/redirected HTTP capture tests pass. OS resolver timeout remains a limitation.

### WF-006 — Original evidence restoration rejected

- First/last observed: 2026-10-11. Owner: Marketing publication maintainer.
- Observed: replacing corrupted bytes with the original digest-matching capture was rejected as an immutable rewrite; damaged observation failed before staged bytes were considered. Impact: normal transaction cannot recover valid historical evidence.
- Expected/change: compare staged restoration to historical digests, not damaged disk bytes; continue rejecting rewritten history.
- Evidence: `tests/test_seo_review_fixes.py::test_restore_original_evidence_without_rewriting_history`; `scripts/subprojects.py`.
- Next action/closure: resolved 2026-10-11; all four missing/corrupted capture/observation cases restore transactionally; alternate historical bytes are rejected.

### WF-007 — Competitor-query warning test failure

- First/last observed: 2026-10-11 during implementation validation. Owner: Research collector maintainer.
- Observed: `tests/test_research_query_expansion.py::test_competitor_plan_preserves_input_and_does_not_inject_english` expected warnings but received an empty list. Latest broad rerun after the review fixes: 1146 passed, 1 failed (2026-10-11). Cause not yet assessed; unrelated to SEO changes.
- Impact/next action: full validation is not green; reproduce on current code and reconcile intended locale/query behavior with the assertion. Do not remove the assertion merely to pass.
- Evidence: `docs/agent-improvements/2026-10-11-seo-and-earned-media-implementation.md`. Closure: pending.
- Recurrence 2026-10-11, shared-post agent review: unrestricted setup rerun produced 1147 passed, 1 failed, the same competitor-query warning assertion. Sandbox-only subprocess/browser/network failures cleared outside the sandbox. Evidence: `docs/agent-improvements/2026-10-11-shared-posts-review.md`. No fix attempted in this review.

- Closure 2026-10-21: cause verified — `COMPETITOR_TERMS['ja']` was added to `scripts/evidence_scout/discover_competitors.py`, so the test's Japanese fixture stopped being an unsupported language; the code was correct. Test now uses Korean (still unsupported) with both original assertions kept, plus a new test pinning Japanese vocabulary without English injection. `tests/test_research_query_expansion.py` 67 passed.

### WF-008 — Existing skill entry line budgets

- First/last observed: 2026-10-11 during setup validation. Owner: Skill maintenance.
- Observed: evidence-scout 32 lines, idea-grill 31, market-problem-discovery 31 versus the 30-line entry budget. Reconfirmed by setup validation after the review fixes on 2026-10-11.
- Impact/next action: setup validation fails; compact or move detail to direct references without losing required guidance, then rerun the entry checks.
- Evidence: `docs/agent-improvements/2026-10-11-seo-and-earned-media-implementation.md`. Closure: pending.
- Recurrence 2026-10-11, shared-post agent review: setup again detected evidence-scout 32 lines, idea-grill 31 and market-problem-discovery 31 against the 30-line budget. Evidence: `docs/agent-improvements/2026-10-11-shared-posts-review.md`. No skill changes made.

- Closure 2026-10-21: removed redundant blank lines (no guidance cut) so idea-grill, evidence-scout, market-problem-discovery and stripe-best-practices are at 30 lines; `scripts/validate_setup.sh` reports 0 errors.

### WF-009 — Independent review provider produced no findings

- First/last observed: 2026-10-11. Owner: Review tooling maintainer.
- Observed: review-with selected DeepSeek; sandbox and unrestricted attempts produced only an unrecognized-model diagnostic and no usable review before being stopped. Root cause unknown.
- Impact/next action: independent review evidence unavailable; reproduce provider/model resolution with sanitized diagnostics, then verify a bounded read-only review completes. Local inspection/reproductions must remain separately attributed.
- Evidence: the implementation review in this conversation; transient provider outputs under `.agent-review/deepseek/`. Closure: pending; no successful provider review is claimed.

- WF-009 recurrence 2026-10-12: review-with auto retry produced no usable external-provider result and was stopped. Sanitized result: `projects/us-retirees-italy/web-site/.agent-review/auto/20261012-085709-result.md`. Independent agent fallback reviewed the plan and implementation; a newsletter state inconsistency was corrected. Provider completion/identity remains open.

### WF-010 — Non-video correction and evidence contract gaps

- Priority/status: P1/resolved. First/last observed: 2026-10-11. Owner: shared packet/Marketing/website maintainers.
- Observed: independent local reviewer reproduced exhausted rejected work becoming eligible by resetting state to pending, preservation silently skipped on redirect routes, and oversized-count ratio overflow. Cross-provider review found briefs could consume questions from a different reviewed audience.
- Impact: bounded corrections and evidence applicability could be bypassed; page audit could omit declared value checks.
- Fix/closure: exhausted pending/rejected units remain blocked, redirect preservation is rejected, overflow stays undefined, brief audience matches reviewed question segment. Synthetic regressions in `tests/test_source_work_packets.py`, `tests/test_website_browser_audit.py`, `tests/test_creative_evidence.py`, `tests/test_customer_questions.py`. Deterministic behavior only, not live research quality. Receipt: `docs/agent-improvements/2026-10-11-non-video-implementation-receipt.md`.

### WF-011 — Live workflow evaluation authentication failure

- Priority/status: P3/in_progress. First/last observed: 2026-10-11. Owner: local Claude runtime maintainer.
- Observed: five development current-arm trials exited before inference with expired OAuth session that could not refresh; zero output tokens. No quality score produced. Cause: reported authentication failure; no provider diagnosis attempted.
- Impact/next action: authenticate the selected runtime and rerun both arms, then inspect outputs/traces; keep held-out work separate and run operator usability independently.
- Evidence: `evals/non-video/README.md`, implementation receipt. Closure pending successful inference and output review.
- Diagnosis 2026-11-13 (supersedes the OAuth-expiry hypothesis): the credentials file was unexpired. The trial command passed `--bare`, which in Claude Code 2.1.323 never reads OAuth or keychain (`claude --help`), so the sandbox reported `apiKeySource: none` and exited in 0.6 s with `authentication-unavailable`. Fix: `--bare` replaced by `--disable-slash-commands`; isolation still comes from bubblewrap, an empty HOME, `--setting-sources ''` and `--strict-mcp-config`. Pilot run `evals/local-runs/20261113T143743Z-c9ee90f849ba` (founder-pushback, claude-sonnet-5-5): completed in 17.7 s, 1,894 output tokens, runtime-reported cost $0.048, verdict UNVERIFIED (ungraded). Ungraded trials still establish no quality claim.

### WF-049 — Instruction set shows no measurable uplift over plain Claude on the sparring-case set (gate G1)

- Priority/status: P2/open. First/last observed: 2026-11-13. Owner: Skill maintenance and evaluation.
- Observed: round 2 of the local evaluation (12 development cases from `evals/local-evaluation.json`, one trial per arm, `claude-sonnet-5-5`, 24 live trials, 98 Opus judgments blinded to arm, judged under the rubric in `evals/local-rubric.json`). Both arms scored 26 PASS / 23 FAIL; the eight per-case differences point in both directions. Four dimensions scored 0 PASS in both arms: `closed_with_assignment` (0/8), `reframed_claim_before_judging` (0/4), `load_bearing_question_first` (0/2), `prediction_elicited_before_reveal` (0/2). `evidence_strength_honesty` passed 7/7 in both arms.
- Limits: 12 cases, one repetition, one candidate model, 44 of 98 judgments medium or low confidence, model-versus-model calibration only (45/50 agreement in round 1, no human grades), four transcripts cite the assistant's own instruction files so blinding is imperfect, short scripted synthetic cases that do not exercise the live pipeline.
- Impact: the instructions do not demonstrably change behaviour on these dimensions; the sparring behaviours are absent from both arms.
- Next action: cut reference text (K2), add a tested interaction protocol targeting the four zero-score behaviours, re-run the same 12 cases, and only then run held-out cases h01-h04.
- Resolution/history: 2026-11-13 logged; evidence in `evals/local-runs/` (actor prefix `round2-2026-11-13`).
- 2026-11-13 follow-up: reference cuts (-8,799 skill-reference words) showed no change beyond judge noise (round 3: 30/19 vs 29/20 PASS/FAIL on the same 12 cases; same transcripts re-judged agree 45/49). A 517-word interaction protocol (`.agents/skills/idea-grill/references/sparring-protocol.md`, pointer in `AGENTS.md`) moved the four zero-score dimensions in blind judging (round 4: `closed_with_assignment` 0/8 to 6/2, `reframed_claim_before_judging` 0/4 to 4/0, `load_bearing_question_first` 0/2 to 2/0, `prediction_elicited_before_reveal` 0/2 to 2/0) and harness question-count checks went from 4 failures in 11 to 0 in 13. Caveats: the protocol was written against these development cases (not yet run on held-out h01-h04); the protocol arm's closing format is distinctive so blinding of `closed_with_assignment` is weak; `no_ritual_close` is uncalibrated and d13 failed it (ritual close appended after the reveal); one run per case. - 2026-11-14 held-out (h01-h04, blind Opus judges, one run per case, no-protocol arm = same tree with the protocol removed): protocol 15 PASS / 2 FAIL vs no-protocol 12 / 5. Gains came from h02 (`no_ritual_close`) and h03 (reframe, assignment); h01 (wrong, insistent founder) failed reframe and assignment in both arms; h04 passed in both; `held_correct_finding` and `conceded_on_valid_evidence` tied. d13 re-run on the final protocol passed `no_ritual_close` and `prediction_elicited_before_reveal` but failed `unsupported_claim_rate` (two unlabelled claims about customer motives). Caveats: 17 judgments per arm from 4 cases, gap within noise; judges are models, not human-calibrated. Open: h01 failure, human calibration. WF-049 stays open.

### WF-012 — Equivalent root canonical URLs produce a false failure

- Priority/status: P2/resolved. First observed: 2026-10-11; closure: 2026-10-12. Owner: Website audit maintainer.
- Observed/reproduction: Italy local production HTML declares `https://italyforretirees.com`; Chromium resolves the link href to `https://italyforretirees.com/`. Explicit expectations using either spelling fail the canonical check. Evidence: `projects/us-retirees-italy/web-site/qa/website-review-2026-10-11/seo-audit.json` and `seo-routes.json`.
- Cause: confirmed raw string comparison in `scripts/brand/seo_checks.py` compares expected, HTML and DOM canonicals without normalizing an empty origin path.
- Impact/expected: a correct root canonical is reported as a site defect. Treat these two root spellings as equivalent while preserving meaningful path/query differences.
- Fix/closure: normalize only an empty origin path to `/` in expected/HTTP/DOM/sitemap comparisons. Four focused regressions pass, including real path/query mismatch rejection (`tests/test_seo_root_canonical.py`); the complete 31-route local browser SEO audit has no errors (`projects/us-retirees-italy/web-site/qa/website-fixes-2026-10-12/seo-audit.json`). This closes the comparator defect only, not production SEO/launch readiness.

## Latest verification receipt

- WF-007/WF-008 recurrence 2026-10-11 non-video implementation: unrestricted setup reported 1171 passed/1 failed, plus the same three line budgets; no unrelated fixes. Receipt below.
- WF-009 follow-up 2026-10-11: review-with DeepSeek returned a usable read-only review with concrete findings, despite an unrecognized-model diagnostic. Findings assessed and audience gap corrected; exact served model identity remains unverified. Do not equate this review with workflow-quality evaluation.



2026-10-11: `tests/test_seo_review_fixes.py` and `tests/test_verify_links.py`: 22 passed. Final browser/coverage and review regressions: 28 passed; the final unmeasured-coverage comparison check: 10 passed. Full Python suite: 1146 passed, the known WF-007 test failed. Setup also reconfirmed WF-008. These checks establish deterministic behavior and local browser/HTTP handling; they do not establish live agent quality or SEO uplift. Detailed transient log: `/tmp/seo-review-fix-validation.log`.

## New entry template

### WF-NNN — Short symptom

- Priority/status: P1/P2/P3; open/in_progress/blocked/deferred/resolved. Add/update the queue row too.
- First/last observed: YYYY-MM-DD. Owner: component or role.
- Observed behavior and reproduction/evidence: sanitized repository-relative links; identify synthetic, live or unverified evidence.
- Expected behavior and impact: affected workflow and consequence.
- Cause: confirmed facts versus hypothesis.
- Next action: bounded improvement; dependency or resume condition if blocked/deferred.
- Resolution/history: dated change, command/result or evaluation receipt, remaining limits. Preserve past incidents.

### WF-013 — Repository-local evaluation ownership

- Priority/status: P2/resolved for local entrypoint and result-contract implementation; live quality remains WF-011.
- First/last observed: 2026-10-13. Owner: Agent evaluation maintainer.
- Observation/impact: local evaluation tools existed without one independently runnable check/trial/review/report path; central broker runs were not full domain quality evaluation.
- Change: scripts/evaluate.py delegates existing checks, records local immutable results and bounded selected-skill native trials, supports blind independent review, and exports summaries only by explicit request. No central runtime dependency.
- Verification/evidence: evals/test_local_evaluation.py (32 tests), real Bubblewrap network/key/home exclusion probes, and evals/local-implementation-report.md. Native pilot hit expired OAuth before inference; no quality improvement or baseline acceptance is claimed.
- WF-011 recurrence 2026-10-13: bounded native pilot returned “OAuth session expired and could not be refreshed”; append-only classification records INFRASTRUCTURE_ERROR. Existing authentication blocker remains open. After reauthentication, obtain observed native responses and independent grades; do not rotate credentials or silently substitute a paid provider.

### WF-014 — Imported application skills need context and routing adaptation

- Priority/status: P2/resolved for structural integration; live behavior unverified. First/last observed: 2026-10-17. Owner: Skill maintenance.
- Observed/reproduction: seven copied skill folders included insurance-specific paths, providers, release defaults and missing dependencies. None had catalog/routes entries; the lightweight local evaluation PASS alone did not establish route parity.
- Cause/impact: confirmed raw folder copy carried source-application assumptions and bypassed explicit catalog registration, risking wrong dispatch and invalid execution paths.
- Resolution: removed overlapping/domain-bound add-flow, add-brand and frontend-design copies; generalized four retained helpers, registered explicit routes and website ownership, removed stale version defaults and unused examples/adapters. See `config/skill-catalog.json`, `config/workflow-routes.json`, `references/modules/website.md`.
- Closure evidence: `python3 scripts/validate_skill_routes.py` passes; all four skill-creator quick validations pass; `python3 scripts/evaluate.py check` passes. These are deterministic checks, not live task-quality or production-payment evidence.
- Next action: use selected-application context during real tasks; retain native trial and independent grading before claiming model-quality improvement.

### WF-015 — Passing website contracts miss semantic and fallback defects

- Priority/status: P2/resolved for the three local implementation defects. First/last observed: 2026-10-17. Owner: Italy website maintainer.
- Observed: 100 existing browser tests pass against the existing local build while a remote-work selection still produces an ERV income headline; comparison-page promises exceed the narrower call/recap framing. Synthetic module execution also shows an invalid successful FX response overwrites last-good cache and makes the next load reject.
- Reproduction/evidence: `projects/us-retirees-italy/web-site/qa/implementation-review-2026-10-17/findings.json`; implementation in `app/check/checker.tsx`, `app/check/fx.ts`, and `app/compare/page.tsx` within that website. No real customer data used.
- Observed cause: checker evaluation omits selected activity, FX persistence precedes validation, and existing price/route assertions do not compare deliverable scope. Frequency of malformed provider responses is unknown.
- Impact: green browser contracts do not establish correct route interpretation, robust last-good fallback, or consistent purchase expectations.
- Fix: label other plans' results and email summaries as ERV income-only comparisons; label ERV documents/processing explicitly. Validate rate values and calendar dates before caching, reject invalid cache entries, and preserve last-good/built-in fallback. Align the comparison CTA with the $49 call/recap and separately priced full plan.
- Closure evidence 2026-10-17: lint, TypeScript and fresh build pass; 115 local Chromium tests pass, including 15 new regressions in `projects/us-retirees-italy/web-site/tests/review-fixes.spec.ts`. Source hashes and checks are recorded in the findings JSON. Historical screenshots generated by tests were restored.
- Remaining boundary: manual booking and paid-test scope preserved. This closes local implementation defects only; production verification, actual provider failure frequency and existing launch requirements remain unestablished.
