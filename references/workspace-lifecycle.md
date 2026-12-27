# Workspace Lifecycle — Resume, Replay, and Run-Manifest

New projects use the independent subproject layout in [subprojects.md](subprojects.md): `business-analysis/`, `branding/`, `digital-assets/website/`, and `digital-assets/others/`. The umbrella has layout version 3; Business reuses case layout version 2. In the case contract below, root means the Business root for new projects and the existing project root for older version-2 projects. Read [case-assessment.md](case-assessment.md) for its authoritative outputs, selection, publication and recovery contract. Root `project-manifest.json` is the explicit version switch. Versioned Business `README.md` is current comparison/navigation; investigated cases have `case_insights.md` as their reader assessment and separate research stage manifests. The root `strategy/` belongs to the single selected execution target. Case changes do not select an idea. Detect versioned projects even before a root research manifest exists.

Before writes, check `history/pending.json`. Recover through `python3 scripts/case_workspace.py recover --workspace <project>`; do not bypass unresolved or outside-edit conflicts. Case collectors use `--workspace <project> --case <id>` and unique immutable run destinations. The allocator saves the reviewed assessment revision in `.case-context.json`; stage writers require that run context or an explicit `expected_assessment_revision`. A stale run may remain historical evidence but cannot close the current case checkpoint. Direct builders require a fresh path under the case's `market_research/.../runs/`.

Explicit migration: inventory files and links, copy the project, then run `python3 scripts/project_workspace.py migrate-cases <copy> --mapping <mapping.json> --decision-id <id> --reason <scope>`. Mapping is an object keyed by stable case ID; each entry has a title and optional sources (project-relative path, locator, applicability). The helper snapshots previous root outputs, registers cases with no inherited passes and no selection, and switches the root version last. Test interruption/recovery and verify original evidence hashes before any separately authorized live migration.

The remaining layout and legacy stage instructions below apply to unversioned projects. Ordinary legacy research continues without creating cases; new business-linked execution requires migration; branding and website builds inside a project are business-linked by default; explicitly standalone work remains independent. Repository-root `research/` and `brand-projects/` roots are retired. A new unrelated request does not inherit another workspace's active track.

## Legacy layout and stage → folder map

```
projects/<project-slug>/
├── project-manifest.json        # controller: links workstream tracks
├── README.md                    # sole current executive narrative
├── market_research/
│   ├── manifest.json            # research stage machine + events (incl. gate overrides)
│   ├── customer_segments/       # segment_selection output
│   ├── customer_journey/        # customer_profile output
│   ├── pain_points/             # problem_validation output; runs/ = evidence collection
│   ├── pain_point_sizing/
│   ├── solution_alternatives/   # competitor/workaround runs, marketing, ads, landscape
│   ├── market_discovery/runs/   # market_discovery stage runs
│   ├── interviews/
│   └── deep_dives/<topic>/
├── strategy/                    # intake/, canvases/, decisions/, gtm/, playbooks/runs/, risks/, experiments/
├── branding/                    # brand track (brand-manifest.json)
├── marketing/                   # our campaigns
├── web-site/                    # website track (website-manifest.json)
└── digital-assets/
```

Pain-first chain: `intake` → `segment_selection` (writes `customer_segments/`) → `customer_profile` (writes `customer_journey/`) → `problem_validation` (writes `pain_points/` incl. web-searched evidence) → downstream. `problem_validation` may only pass with evidence artifacts under `market_research/pain_points/`; commitment stages (`business_model_draft`, `offer_validation`, `mvp_or_pilot`, `first_customers`, `channel_validation`, `synthesis`) require that gate. `update_stage(..., override="<reason>")` bypasses a gate and records `gate_override:<stage>:<reason>` in the manifest's `events`.

## Purpose

Every research workflow must check for existing project workspaces before creating new ones. Reuse an explicit workspace choice or clear continuation instruction from the conversation; ask only when the target or new-versus-resume intent is unresolved.

Branding and website workflows are independent tracks. Do not run the research-workspace check, market discovery, or idea validation merely because a user asks for a brand or website. When those tracks are requested, inspect only the relevant project/brand manifests:

```bash
ls -d projects/*/project-manifest.json projects/*/branding/brand-manifest.json 2>/dev/null
```

Present matching workspaces with their active track, revision, next action, and blockers. Ask whether to continue the selected workspace or start a new one. A website may consume an explicitly linked, immutable `business-to-brand.json` snapshot; it must not silently read live research files. Brand/website tracks linked to a venture's controller before its pain gate passed are marked `validated: false` in the link and carry an open blocker.

## Checking for Existing Workspaces

Before any research workflow (market-problem-discovery, evidence-scout, idea-grill), run:

```bash
ls -d projects/*/market_research/manifest.json 2>/dev/null
```

If the command returns paths, read each manifest's key fields:

```bash
python3 -c "
import json, pathlib
for p in pathlib.Path('projects').glob('*/market_research/manifest.json'):
    m = json.loads(p.read_text())
    print(f\"{p.parent.parent.name} | stage: {m['current_stage']} | updated: {m['updated_at']} | next: {m['next_action']}\")
"
```

## Presenting Options

When existing workspaces are found and the conversation has not already resolved the choice, present them as numbered options:

```
I found existing research workspaces:

1. <project-slug-1> — stage: <stage>, last updated: <date>
   Next action: <next_action>
2. <project-slug-2> — stage: <stage>, last updated: <date>
   Next action: <next_action>

Which path: continue [1], continue [2], or start new research?
```

Include the `next_action` field so the user knows what they were doing. If `open_blockers` is non-empty, surface those too.

## Resuming a Workspace

When the user chooses to continue a workspace:

1. Read the full `market_research/manifest.json` to understand the current stage and all completed stages.
2. Read the latest artifacts from the completed stages (evidence, competitors, reports).
3. Read the `run-manifest.json` from the most recent run if it exists.
4. Resume from the current stage's `next_action` field. For owner actions apply `references/marketing-execution.md`: parse accepted rows from the active track manifest, load their linked details, and reconcile completed/deferred states before proposing work. Optional tasks do not become blockers.
5. Do not re-run completed stages unless the user explicitly asks or source data has materially changed.

## Current executive document

For a registered versioned case, maintain `cases/<id>/case_insights.md` under the Business root as the one self-contained reader assessment. Publish updates after coherent batches of reviewed findings and answered questions, including while research continues. Clearly state provisional conclusions and remaining questions. Integrate material findings from all runs, deep dives and answered founder questions; state the scoped customer problem, demand and market size if supportable, alternatives, feasibility, risks, contradictions, recommendation and next decisions. A current progress snapshot is not final delivery. Use [case-insights.md](case-insights.md) for the source inventory, semantic review, freshness and publication process. Supporting narratives belong under their existing research paths. Keep skill coverage, stage status and run details in internal state, outside the client narrative. Business root README compares cases; umbrella README navigates subprojects.
For multi-run case research, resume the registered `research_assignment` in that case's manifest. Its parent source plan must contain every declared capture run in `capture_inputs`; use `validate_research_completion.py --check assignment` to find missing locale cells or stale bindings before attempting final delivery. The registration changes the insight inventory digest, so refresh the current progress narrative after a material scope correction. A primary-research handoff is an unresolved customer input, not evidence that interviews occurred.

For an unversioned legacy research workspace, keep its existing project-root README as its current executive narrative until an explicitly scoped migration. After material follow-ups, update its affected sections, preserve previous decisions in history, and keep source and experiment baselines intact. Do not silently migrate a workspace or overwrite its README. For a versioned case with an older case README, reconcile its contents with original sources and convert it through the case publisher; do not treat that README as a new evidence source.

## Per-Run Manifest

Each research run (evidence collection, market discovery, competitor discovery) writes a `run-manifest.json` in its run directory:

```json
{
  "run_id": "<timestamp>-<topic-slug>",
  "subject": "<topic>",
  "run_date": "<ISO timestamp>",
  "run_type": "evidence_collection | market_discovery | competitor_discovery | competitor_marketing | playbook_research",
  "current_stage": "<stage name>",
  "stage_status": "in_progress | passed | failed | conditional_pass",
  "gate_result": "not_run | pass | fail | conditional_pass",
  "artifacts": ["path/to/evidence.jsonl", "path/to/report.md"],
  "sources": ["reddit", "google_trends", "youtube"],
  "open_gaps": ["missing X source", "weak Y signal"],
  "blocked_reason": "",
  "next_action": "Review evidence before synthesis",
  "events": [
    {"ts": "2026-07-18T12:00:00Z", "event": "collection_started"},
    {"ts": "2026-07-18T12:05:00Z", "event": "collection_completed", "record_count": 15}
  ]
}
```

## Replay from Last Passed Gate

A failed or interrupted run should resume from the last passed gate. Do not restart from Stage 0 unless entity identity, scope, or source availability materially changed.

To resume:

1. Read the `run-manifest.json` from the target run directory.
2. Check the `current_stage` and `gate_result`.
3. If `gate_result` is `pass` or `conditional_pass`, proceed to the next stage.
4. If `gate_result` is `fail`, re-attempt the current stage with adjusted parameters.
5. If `gate_result` is `not_run`, start from that stage.

## Project Repositories

Each `projects/<slug>/` is its own private git repository (`projects/` stays ignored by this public one). `init_project.py` creates it; `scripts/project_repo.py` saves, checks and pushes. The website keeps its own repository for Vercel: the project repository ignores it and records its path, remote (no credentials) and commit in `linked-repos.json`.

One-time setup in this repository: `git config strategist.projectName "Your Name"` and `git config strategist.projectEmail you@example.com`.

Per project, with the user's approval: create a private remote, `git remote add origin <url>`, confirm it is private, run `git config strategist.autopush true`, push once and confirm it arrived. Until then each session start says `<slug> has no copy outside this computer`: local commits are history, not backup.

A hook saves changed projects at session start and end and pushes where autopush is on. It refuses zeroed or over-50 MB files and names them at the next start. `python3 scripts/project_repo.py check` finds zeroed files; `status` lists each project.

## Project Workspace Cleanup

If the user explicitly says to start fresh and discard existing work, ask for confirmation before deleting anything. Never delete a workspace silently.

## Project Subagents

Project subagents in `.claude/agents/` run bounded work packets with restricted tools and explicit output contracts.
