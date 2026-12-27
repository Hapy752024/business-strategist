#!/usr/bin/env python3
"""Deterministically select the narrowest specialist workflow."""

from __future__ import annotations

import argparse
import functools
import sys
import json
import re
import time

try:
    from scripts.evidence_scout.workspace import manifest_lock, write_json, _receipt_current
except ModuleNotFoundError:  # Direct CLI execution from scripts/.
    from evidence_scout.workspace import manifest_lock, write_json, _receipt_current
from pathlib import Path
try:
    from scripts import case_workspace as cases
    from scripts import subprojects
except ModuleNotFoundError:
    import case_workspace as cases
    import subprojects
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
ROUTES_PATH = ROOT / "config" / "workflow-routes.json"
CATALOG_PATH = ROOT / "config" / "skill-catalog.json"
PAIN_GATE_MANIFEST_REL = Path("market_research") / "manifest.json"
PAIN_GATE_CONCEPTS = ["customer_segments", "customer_journey", "pain_points"]
# Former skill name -> route ID it served before a family merge. Route IDs never change, so old intents,
# manifests and receipts keep working; the packet's alias_note names the skill that now serves the route.
SKILL_ALIASES: dict[str, str] = {
    "brand-designer": "standalone-brand",
    "brand-discovery-interviewer": "brand-discovery-interviewer",
    "brand-workspace-manager": "brand-workspace-manager",
    "brand-guideline-researcher": "brand-research",
    "brand-typography-researcher": "brand-typography-researcher",
    "brand-strategy-director": "brand-strategy-director",
    "brand-guidelines-writer": "brand-guidelines-writer",
    "brand-exporter": "brand-exporter",
    "brand-quality-reviewer": "brand-quality-reviewer",
    "brand-ui-kit-producer": "brand-ui-kit-producer",
    "brand-ui-component-producer": "brand-ui-component-producer",
    "brand-motion-designer": "brand-motion-designer",
    "brand-frontend-app-designer": "app-ui",
    "competitor-scout": "competitor-discovery",
    "competitive-landscape-builder": "competitive-landscape",
    "competitor-marketing-analyzer": "competitor-analysis",
    "startup-challenge-panel": "startup-challenge-panel",
    "strategy-draft-tournament": "strategy-draft-tournament",
    "service-customer-perspective-challenger": "service-customer-perspective-challenger",
    "business-archetype-playbook-researcher": "business-archetype-playbook-researcher",
    "growth-case-analyzer": "growth-case-analyzer",
    "marketing-strategy-builder": "marketing-strategy",
    "social-digital-marketing-planner": "social-marketing",
    "social-media-idea-validator": "social-media-idea-validator",
    "archetype-gtm-strategist": "gtm-strategy",
    "company-operating-system": "company-operations",
    "interview-bridge": "interview-bridge",
    "saas-fintech-pilot-designer": "saas-fintech-pilot-designer",
    "geo-audit": "geo-audit",
    "stripe-best-practices": "stripe-best-practices",
    "webapp-testing": "webapp-testing",
    "pre-release-regression": "pre-release-regression",
}
# Website-skill routes absorbed from former non-design helpers keep their former packet: no standalone/business-linked
# design branch, website subproject or strategy-plan gate (frozen at 3943842, before the merge). Keyed on route ID so a
# pain-gated website route can never share the exemption through a mode name.
WEBSITE_HELPER_ROUTES = {"geo-audit", "stripe-best-practices"}


def _normalized(phrase: str) -> str:
    return re.sub(r"[-–—]", " ", phrase.casefold())


@functools.lru_cache(maxsize=None)
def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    # Lookarounds instead of \b so phrases that start or end with punctuation ("A/B test") still need word edges.
    # A phrase ending in a letter also matches its last word inflected (-s, -es, -ing): "A/B tests", "A/B testing".
    normalized = _normalized(phrase)
    inflection = r"(?:s|es|ing)?" if re.search(r"[^\W\d_]$", normalized) else ""
    return re.compile(r"(?<!\w)" + re.escape(normalized) + inflection + r"(?!\w)")


def _phrase_spans(phrase: str, text: str) -> list[tuple[int, int]]:
    """Every (start, end) where the phrase occurs as whole words in normalized text, overlaps included."""
    pattern, spans, match = _phrase_pattern(phrase), [], None
    match = pattern.search(text)
    while match:
        spans.append(match.span())
        match = pattern.search(text, match.start() + 1)
    return spans


def phrase_in(phrase: str, text: str) -> bool:
    """The one routing matcher: the phrase occurs in normalized text as whole words, case-insensitively (hyphens and
    dashes read as spaces), its last word optionally inflected with -s/-es/-ing when the phrase ends in a letter:
    "landing page" matches "landing pages", "A/B test" matches "A/B testing", "FAL" does not match "falsify"."""
    return _phrase_pattern(phrase).search(text) is not None


def load_routes() -> list[dict[str, Any]]:
    return json.loads(ROUTES_PATH.read_text(encoding="utf-8"))["routes"]


def infer_mode(skill: str, request: str) -> tuple[str | None, list[str]]:
    """Pick a skill's route from plain text: (route_id, []) when one route uniquely scores highest on its
    `match` phrases (count of phrases found as whole words by `phrase_in`), or when nothing matches and the skill
    has one `plain_text_default` route; else (None, candidate route IDs)."""
    text = _normalized(request)
    # Spelling variants of one phrase ("go to market"/"go-to-market") count once.
    scores = {r["id"]: sum(1 for phrase in {_normalized(p) for p in r.get("match", [])} if phrase_in(phrase, text))
              for r in load_routes() if r["skill"] == skill}
    best = max(scores.values(), default=0)
    top = [rid for rid, score in scores.items() if score == best]
    if best > 0 and len(top) == 1:
        return top[0], []
    # A host skill that absorbed another keeps its own route as the default when no phrase matches,
    # so plain text that worked while it was single-mode still works (e.g. evidence-scout).
    default = [r["id"] for r in load_routes() if r["skill"] == skill and r.get("plain_text_default")]
    if best == 0 and len(default) == 1:
        return default[0], []
    return None, (top if best > 0 else list(scores))


def load_catalog() -> dict[str, dict[str, Any]]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))["skills"]


def module_contract(skill: str) -> tuple[str, str] | tuple[None, None]:
    modules = json.loads(CATALOG_PATH.read_text(encoding='utf-8')).get('modules', {})
    for name, module in modules.items():
        if skill in module.get('skills', []):
            return name, module['reference']
    return None, None


def specialist_owner(skill: str) -> str | None:
    owners = json.loads(CATALOG_PATH.read_text(encoding='utf-8')).get('specialist_owners', {})
    return next((owner for owner, names in owners.items() if skill in names), None)


def checked_references(metadata: dict[str, Any], root: Path) -> list[str]:
    """Check bound instructions are available; this does not prove they were read."""
    references = metadata.get("required_references", [])
    if not isinstance(references, list) or any(not isinstance(p, str) or not p for p in references):
        raise ValueError("Required references must be a list of nonempty relative paths")
    for relative in references:
        path = root / relative
        if (Path(relative).is_absolute() or not path.resolve().is_relative_to(root.resolve())
                or not path.is_file() or not path.stat().st_size):
            raise ValueError(f"Required reference missing, empty or outside repository: {relative}")
    return list(dict.fromkeys(references))


def missing_strategy_stages(manifest_path: Path | None, required: list[str]) -> list[str]:
    """Reuse explicit passed checkpoints, never infer a pass from filenames/text."""
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path else {}
    except (OSError, json.JSONDecodeError):
        data = {}
    stages = data.get("stages", {}) if isinstance(data, dict) else {}
    if isinstance(data, dict) and data.get('case_id'):
        root = cases.locate(manifest_path)
        try:
            cases.sources_current(root, data)
        except (ValueError, OSError):
            return list(required)
    missing = []
    for name in required:
        checkpoint = stages.get(name, {}) if isinstance(stages, dict) else {}
        valid = (isinstance(checkpoint, dict) and checkpoint.get("status") == "passed"
                 and checkpoint.get("gate_result") in {"pass", "conditional_pass"})
        if isinstance(data, dict) and data.get('case_id'):
            valid = valid and checkpoint.get('reviewed_revision') == data.get('assessment_revision')
        artifacts = checkpoint.get("artifacts", []) if isinstance(checkpoint, dict) else []
        valid = valid and isinstance(artifacts, list) and bool(artifacts)
        for artifact in artifacts if isinstance(artifacts, list) else []:
            relative = artifact.get("path") if isinstance(artifact, dict) else None
            if not isinstance(relative, str) or not relative or manifest_path is None:
                valid = False
                continue
            if Path(relative).is_absolute():
                valid = False
                continue
            project_root = cases.locate(manifest_path)
            root = cases.resolve(project_root, data['case_id']) if project_root and data.get('case_id') else manifest_path.parent.parent.resolve()
            path = root / relative
            try:
                if project_root:
                    cases.safe(project_root, str(path.relative_to(project_root)))
                valid = valid and path.resolve().is_relative_to(root) and path.is_file() and path.stat().st_size > 0
            except (OSError, ValueError):
                valid = False
        if not valid:
            missing.append(name)
    return missing


PROJECT_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


def check_project_slug(project_slug: str) -> None:
    """Reject anything but a top-level project directory name; real and eval projects follow one rule."""
    if not PROJECT_SLUG_RE.fullmatch(project_slug):
        raise ValueError(f"Project must be a lowercase project slug, not a path: pass the top-level directory name "
                         f"under projects/ (for projects/my-topic/ use --project my-topic); got {project_slug!r}")


def pain_gate_state(project_slug: str, case_id: str = "") -> tuple[bool, Path | None]:
    """Return (passed, manifest_path) for a project's pain-first gate.

    A missing or unreadable research manifest means the gate has not passed:
    no evidence-backed segment/journey/pain analysis exists yet.
    """
    check_project_slug(project_slug)
    projects_root = ROOT / "projects"
    project_root = subprojects.business(projects_root / project_slug)
    manifest_path = project_root / PAIN_GATE_MANIFEST_REL
    if (project_root / cases.PROJECT).is_file() and cases.load(project_root / cases.PROJECT).get('layout_version') == 2:
        manifest_path = cases.resolve(project_root, case_id) / PAIN_GATE_MANIFEST_REL
    # Reject symlinked components even when they lead to another project in-repo.
    for path in (projects_root, manifest_path.parent.parent, manifest_path.parent, manifest_path,
                 manifest_path.parent / "manifest.lock"):
        if path.is_symlink():
            raise ValueError("Project gate paths must not be symlinks")
    if not manifest_path.exists():
        return False, None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False, manifest_path
    stages = data.get("stages") if isinstance(data, dict) else None
    gate = stages.get("problem_validation") if isinstance(stages, dict) else None
    passed = (isinstance(gate, dict) and gate.get("status") == "passed"
              and gate.get("gate_result") in ("pass", "conditional_pass"))
    if isinstance(data, dict) and data.get('case_id'):
        passed = passed and gate.get('reviewed_revision') == data.get('assessment_revision')
        try:
            scope = cases.resolve(project_root, case_id)
            passed = passed and _receipt_current(scope, gate, case_id=case_id, revision=data.get('assessment_revision'))
        except (ValueError, OSError):
            passed = False
        try:
            cases.sources_current(project_root, data)
        except (ValueError, OSError):
            passed = False
        passed = passed and not missing_strategy_stages(manifest_path, ['problem_validation'])
    elif isinstance(gate, dict):
        passed = passed and _receipt_current(manifest_path.parent.parent, gate)
    return passed, manifest_path


def record_gate_override(manifest_path: Path, route_id: str, override_id: str = "", stages=(),
                         source: str = "cli", reason: str = "") -> None:
    """Append an auditable override event to the research manifest.

    ``source`` is ``cli`` for a founder's ``--override-gate`` and ``agent_envelope`` for the Skill hook, so audits can
    tell a terminal decision from an agent-authored one; ``reason`` carries the quoted user words when given."""
    if source not in {"cli", "agent_envelope"}:
        raise ValueError("override source must be cli or agent_envelope")
    provenance = {"source": source, **({"override_reason": reason} if reason else {})}
    modern = cases.locate(manifest_path)
    if modern:
        data = cases.load(manifest_path)
        event_name = f'routing_gate_override:{route_id}'
        generation = cases.read_project(modern)['selection_generation']
        # Idempotent: one override decision is one event, whether recorded by the CLI (no id) or the Skill hook (derived id).
        previous = next((e for e in data['events'] if e.get('event') == event_name
                         and ((override_id and e.get('override_id') == override_id)
                              or (e.get('stages') == list(stages) and e.get('assessment_revision') == data.get('assessment_revision')
                                  and e.get('selection_generation') == generation
                                  and e.get('source', 'cli') == source))), None)
        if previous:
            if (previous.get('assessment_revision') != data.get('assessment_revision') or previous.get('stages') != list(stages)
                    or previous.get('selection_generation') != cases.read_project(modern)['selection_generation']):
                raise ValueError('stale override decision; current-scope authorization required')
            return
        data['events'].append({'ts': cases.now(), 'event': event_name, 'override_id': override_id,
                               'assessment_revision': data.get('assessment_revision'), 'stages': list(stages),
                               'selection_generation': cases.read_project(modern)['selection_generation'],
                               **provenance})
        m = cases.read_project(modern)
        import uuid
        cases.publish_locked(modern, {str(manifest_path.relative_to(modern)): cases.encoded(data)}, expected_revision=m['manifest_revision'],
                             decision_id='override-' + uuid.uuid4().hex, reason='Explicit user evidence override: ' + route_id)
        return
    with manifest_lock(manifest_path.parent.parent):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Cannot audit gate override: unreadable research manifest") from exc
        if not isinstance(data, dict) or not isinstance(data.get("events"), list):
            raise ValueError("Cannot audit gate override: manifest requires an events list")
        if any(isinstance(event, dict) and event.get("event") == f"routing_gate_override:{route_id}"
               and override_id and event.get("override_id") == override_id
               for event in data["events"]):
            return
        data["events"].append({
            **({"override_id": override_id} if override_id else {}),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "event": f"routing_gate_override:{route_id}",
            **provenance,
        })
        data["manifest_revision"] = int(data.get("manifest_revision", 0)) + 1
        data["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        write_json(manifest_path, data)


# A conservative fallback, not a language parser. The caller should supply
# intent/scope for complex phrasing, quotations and multi-step requests.
ACTION = r"(?:build|create|develop|design|write|draft|find|discover|analy[sz]e|make|plan|prepare|run|verify|research|check)"


def _request_outcomes(request: str) -> tuple[str, list[str], str]:
    """Return (normalized text, outcome clauses, outcome text): the text routing phrases are matched against.

    Negated clauses ("do not ...", "keep ... unchanged") and include/with/cover elaborations are dropped."""
    text = _normalized(request)
    clauses = re.split(r"(?<!next)\.|[;!?\n]|\bbut\b|(?:,\s*(?:then\s+)?|\band(?:\s+then)?\b|\bthen\b)\s*(?=(?:also\s+)?(?:(?:do not|don't|don’t|never)\s+)?" + ACTION + r"\b)", text)
    clauses = [re.split(r"\bwithout\b", clause, maxsplit=1)[0] for clause in clauses]
    actionable = [clause for clause in clauses if not re.search(
        r"\b(do not|don't|don’t|never|not asking|no need to)\b|"
        r"\b(keep|leave)\b.*\b(unchanged|as is|intact)\b", clause)]
    # Include/with/cover clauses elaborate an outcome, not a second workflow.
    outcomes = [re.split(r"\b(?:including|with|covering)\b", clause, maxsplit=1)[0]
                for clause in actionable
                if not re.match(r"\s*(?:and\s+)?(?:include|including|cover|covering|with)\b", clause)]
    return text, outcomes, " ".join(outcomes)


def _phrase_hits(route: dict[str, Any], outcome_text: str) -> list[str]:
    return [phrase for phrase in route.get("match", []) if phrase_in(phrase, outcome_text)]


def matched_routes(request: str) -> list[dict[str, Any]]:
    """Every route whose match phrases occur in the request, by the router's own matching rules (`phrase_in`:
    whole words, optional -s/-es/-ing inflection, over the outcome text), once per route ID, in route order, with
    ``matched`` hits."""
    _, _, outcome_text = _request_outcomes(request)
    matched = []
    for index, route in enumerate(load_routes()):
        hits = _phrase_hits(route, outcome_text)
        if hits:
            matched.append({**route, "matched": hits, "order": index})
    return list({route["id"]: route for route in matched}.values())


def co_matched_routes(request: str, route_id: str) -> list[dict[str, Any]]:
    """Matched routes other than ``route_id`` that ask for a second workflow: every matched route except those whose
    phrase occurrences all lie strictly inside the winner's own phrases. The router gates each of them; the Skill
    hook uses the same list for plain text."""
    _, _, outcome_text = _request_outcomes(request)
    winner = next((route for route in load_routes() if route["id"] == route_id), {})
    winner_hits = _phrase_hits(winner, outcome_text)
    return [other for other in matched_routes(request)
            if other["id"] != route_id and not _shadowed(other, winner_hits, outcome_text)]


def _spans(phrases: list[str], text: str) -> list[tuple[int, int]]:
    return [span for phrase in phrases for span in _phrase_spans(phrase, text)]


def _shadowed(route: dict[str, Any], winner_hits: list[str], outcome_text: str) -> bool:
    """True when every occurrence of the route's phrases lies strictly inside a longer occurrence of the winner's
    matched phrases ("landing page" inside "landing page test"): that text asks for the winner's workflow. A phrase
    both routes claim verbatim ("validation page") is not shadowed; the other route's gate still applies."""
    covers = _spans(winner_hits, outcome_text)
    return all(any(a <= start and end <= b and (a, b) != (start, end) for a, b in covers)
               for start, end in _spans(route["matched"], outcome_text))


def _route_request(
    request: str,
    *,
    intent: str = "",
    active_manifest: dict[str, Any] | None = None,
    task_scope: str = "",
    continue_workspace: bool = False,
    project: str = "",
    case_id: str = "",
    override_gate: bool = False,
    check_skill: str = "",
    override_id: str = "",
    override_stages: list[str] | None = None,
    override_source: str = "cli",
    override_reason: str = "",
    entry_mode: str | None = None,
    standalone_brief: str = '',
    standalone_reason: str = '',
    subproject: str = '',
) -> dict[str, Any]:
    """Return a reproducible route packet from an explicit intent or phrase match."""
    if override_gate and not project:
        raise ValueError("Gate override requires --project and an existing research manifest")
    if override_stages is not None and (not isinstance(override_stages, list) or any(not isinstance(s, str) or not s for s in override_stages)):
        raise ValueError('override_stages must be a list of named evidence prerequisites')
    text, outcomes, outcome_text = _request_outcomes(request)
    if task_scope not in {"", "focused", "execution", "strategy"}:
        raise ValueError(f"Unknown task scope: {task_scope}")
    requested_intent = intent.strip().casefold()
    routes = load_routes()
    former_skill = requested_intent if requested_intent in SKILL_ALIASES else ''
    if former_skill:
        requested_intent = SKILL_ALIASES[former_skill]
    # Explicit specialist names are aliases only when they identify one route.
    # Multi-mode specialists (e.g. website build/experiment) need the route ID.
    if requested_intent and not any(route["id"].casefold() == requested_intent for route in routes):
        aliases = [route for route in routes if route["skill"].casefold() == requested_intent]
        if len(aliases) == 1:
            requested_intent = aliases[0]["id"].casefold()
    if requested_intent and not any(route["id"].casefold() == requested_intent for route in routes):
        modes = [route["id"] for route in routes if route["skill"].casefold() == requested_intent]
        if modes:
            raise ValueError(f"Skill {intent} has several routes; use one route ID as the intent: {', '.join(modes)}")
        raise ValueError(f"Unknown route intent: {intent}")
    candidates: list[tuple[int, int, dict[str, Any]]] = []
    for index, route in enumerate(routes):
        if requested_intent and route["id"].casefold() == requested_intent:
            candidates.append((10_000, 1, {**route, "matched": [f"intent:{intent}"], "order": index}))
            continue
        hits = _phrase_hits(route, outcome_text)
        if hits:
            # Longer phrases are more specific; index is a stable tie-breaker.
            candidates.append((max(map(len, hits)), len(hits), {**route, "matched": hits, "order": index}))
    if candidates:
        _, _, selected = max(candidates, key=lambda item: (item[0], item[1], -item[2]["order"]))
        reason = "explicit intent" if requested_intent else "explicit phrase match"
    else:
        selected = {
            "id": "clarify",
            "skill": "business-strategist",
            "forbidden": [],
            "matched": [],
            "order": -1,
        }
        reason = "no route phrase matched"
    # Only a continuation with no new routed action may inherit a track.
    continuation = continue_workspace or bool(re.fullmatch(
        r"\s*(continue|resume|proceed)(\s+(this|the|our)(\s+workspace|\s+project)?)?[.!]?\s*", text))
    if active_manifest and not requested_intent and not candidates and continuation:
        route_id = {"website": "website-build", "brand": "standalone-brand"}.get(active_manifest.get("active_track"))
        if route_id:
            selected = {**next(route for route in routes if route["id"] == route_id), "matched": ["workspace continuation"]}
            reason = "explicit workspace continuation"
    # Distinct independently requested workflows need semantic resolution. Winners are keyed on route ID, not
    # skill: a merged skill serves several routes (some pain-gated), and two of its workflows in one request
    # must still clarify rather than let one route carry the other past its gate.
    if not requested_intent and len(candidates) > 1:
        clause_winners = set()
        for clause in outcomes:
            matches = [(length, hits, candidate) for length, hits, candidate in candidates
                       if any(phrase_in(phrase, clause)
                              for phrase in candidate["matched"])]
            if matches:
                clause_winners.add(max(matches, key=lambda item: (item[0], item[1], -item[2]["order"]))[2]["id"])
        if len(clause_winners) > 1:
            selected = {"id": "clarify", "skill": "business-strategist", "matched": []}
            reason = "multiple requested workflows; resolve scope before dispatch"
    packet_args = dict(outcome_text=outcome_text, task_scope=task_scope, project=project, case_id=case_id,
                       entry_mode=entry_mode, standalone_brief=standalone_brief, standalone_reason=standalone_reason,
                       override_gate=override_gate, override_stages=override_stages)
    # Overrides found while evaluating gates; recorded once per request after every matched route was checked.
    overrides: list[tuple[Path, str]] = []
    packet = _route_packet(selected, reason, former_skill=former_skill, check_skill=check_skill,
                           subproject=subproject, overrides=overrides, **packet_args)
    matched = matched_routes(request)
    packet["matched_route_ids"] = [route["id"] for route in matched]
    if selected["id"] != "clarify" and not packet.get("gate_blocked"):
        _gate_matched_routes(packet, co_matched_routes(request, selected["id"]), overrides, packet_args)
    if overrides and not packet.get("gate_blocked"):
        # One override per request: the first gate it lifted (the winner's, else the first matched route's in route
        # order) names the audited event, and that single decision covers every other matched route's gate.
        manifest_path, route_id = overrides[0]
        record_gate_override(manifest_path, route_id, override_id, override_stages or [],
                             source=override_source, reason=override_reason)
        packet["gate_override"] = True
    return packet


def _gate_matched_routes(packet: dict[str, Any], others: list[dict[str, Any]], overrides: list[tuple[Path, str]],
                         packet_args: dict[str, Any]) -> None:
    """Block the packet when another matched route would be gate-blocked had it won.

    The specialist receives the whole request, so gated work named next to the winner must pass its own gate.
    Each other matched route (by route ID) is evaluated by the winner's own gate logic with the caller's entry mode,
    task scope, project and case; the winner's skill check and output subproject do not apply to it. ``others`` comes
    from `co_matched_routes` (shadowed routes excluded). The first blocking route in route order names the gate."""
    way_in = ''
    if packet.get('experiment_card'):
        way_in = _smoke_test_way_in(packet_args['project'], Path(packet['case_context']['project_root']), packet_args['case_id'])
    for route in others:
        try:
            other = _route_packet(route, "explicit phrase match", former_skill="", check_skill="",
                                  subproject="", overrides=overrides, **packet_args)
        except ValueError as exc:
            raise ValueError(f"matched route {route['id']} cannot run with this request: {exc}{way_in}") from exc
        if other.get("default_entry_mode") == "business_linked":
            # Leaving the gated default for any matched route is the same choice as leaving it for the winner.
            packet["default_entry_mode"] = "business_linked"
        if other.get("gate_blocked"):
            packet.update(gate_blocked=True, gate=other["gate"], gate_route_id=route["id"],
                          first_skill=other.get("first_skill"),
                          reason=(f"{packet['reason']}; the request also matches gated route {route['id']} "
                                  f"({other['gate']}): {other.get('reason', other['gate'])}{way_in}"))
            packet.pop("gate_override", None)
            return


def _approval_problem(project_root: Path, case_id: str, card: dict[str, Any]) -> str:
    """Why the budget approval stored by experiment-approve no longer holds, else ''."""
    refs = card.get('authorization_refs')
    if not isinstance(refs, list) or not refs:
        return f"card {card['id']} names no budget approval"
    for ref in refs:
        if not isinstance(ref, dict):
            return f"the budget approval reference of card {card['id']} is malformed"
        if not ref.get('digest'):
            return f"the budget approval reference of card {card['id']} has no digest"
        try:
            current, _ = cases.budget_approval(project_root, case_id, ref)
        except ValueError as exc:
            return f"card {card['id']}: {exc}"
        if current['digest'] != ref['digest']:
            return f"the budget approval of card {card['id']} changed after experiment-approve"
    return ''


def _smoke_test_state(project_root: Path, case_id: str) -> tuple[str, str, str]:
    """(card that opens the test page, planned card, note on refused and unreadable cards) of a case; '' for none.

    Only smoke-test cards unchanged since planning count; the first by card ID wins."""
    try:
        folder = cases.resolve(project_root, case_id) / cases.EXPERIMENTS if case_id else None
    except ValueError:  # unknown case: the ordinary checks answer
        folder = None
    opened = planned = problem = ''
    unreadable = []
    for path in sorted(folder.glob('E-*.json')) if folder else []:
        try:
            card = cases.load(path)
        except (ValueError, OSError):
            card = None
        if not isinstance(card, dict) or not isinstance(card.get('id'), str):
            unreadable.append(path.name)
            continue
        if (card.get('library_id') not in cases.SMOKE_TEST_CARDS or any(key not in card for key in cases.FROZEN_FIELDS)
                or card.get('frozen_digest') != cases.frozen_digest(card)):
            continue
        if card.get('status') == 'planned':
            planned = planned or card['id']
        elif card.get('status') in ('approved', 'running') and not opened:
            refusal = _approval_problem(project_root, case_id, card)
            opened = '' if refusal else card['id']
            problem = problem or refusal
    note = f'. The smoke-test card does not open the page: {problem}' if problem and not opened else ''
    if unreadable:
        note += '. Unreadable experiment card ignored: ' + ', '.join(unreadable)
    return opened, planned, note


def _budget_files(project_root: Path, case_id: str, card_id: str) -> str:
    """The budget files a card names, each in backticks and from the repository root; '' when it names none."""
    try:
        refs = cases.experiment_card(project_root, case_id, card_id)['authorization_refs']
        paths = [(project_root / ref['path']).relative_to(ROOT) for ref in refs]
    except (ValueError, KeyError, TypeError, OSError):  # a card edited by hand; experiment-approve says what is wrong
        return ''
    return ''.join(f'`{path}` ' for path in paths if path.name == cases.BUDGET_FILE)


def _smoke_test_way_in(project: str, project_root: Path, case_id: str) -> str:
    """The sentence a blocked validation page adds: the next command that leads to the page through a smoke test."""
    scope = f'--project {project} --case {case_id or "<id>"}'
    opened, planned, note = _smoke_test_state(project_root, case_id)
    if opened:
        return (note + '. The approved smoke-test card opens only the test page: `python3 scripts/route_workflow.py '
                f'"Build the smoke test page" --intent validation-page --task-scope execution '
                f'--check-skill brand-website-designer-builder {scope}`')
    if planned:
        return (note + '. Smoke-test way in, without selecting the case: the founder fills in and approves the budget file '
                f'{_budget_files(project_root, case_id, planned)}of the planned card, then run '
                f'`python3 scripts/case_workspace.py experiment-approve --workspace projects/{project} --case {case_id} '
                f'--experiment {planned} --decision-id approve-{planned.lower()} --reason "<founder decision>"`')
    return (note + '. Smoke-test way in, without selecting the case: an unchanged smoke-test card with a valid budget approval '
            'opens this page; design one with '
            f'`python3 scripts/route_workflow.py "Design a smoke test" --intent smoke-test-design --task-scope strategy '
            f'--check-skill opportunity-risk-designer {scope}`')


def _route_packet(selected: dict[str, Any], reason: str, *, former_skill: str,
                  check_skill: str, subproject: str, overrides: list[tuple[Path, str]], outcome_text: str,
                  task_scope: str, project: str, case_id: str, entry_mode: str | None, standalone_brief: str,
                  standalone_reason: str, override_gate: bool, override_stages: list[str] | None) -> dict[str, Any]:
    """Build the route packet for ``selected`` and apply its gates; a lifted override is appended to ``overrides``
    for the caller to record, never recorded here."""
    skill = selected["skill"]
    catalog = load_catalog()
    if skill not in catalog:
        raise ValueError(f"Route targets uncatalogued skill: {skill}")
    metadata = {**catalog[skill], **catalog[skill].get("modes", {}).get(selected.get("mode", "default"), {})}
    if check_skill and (skill == "business-strategist" or check_skill != skill
                        or check_skill in selected.get("forbidden", [])):
        merged_note = ''
        if check_skill in SKILL_ALIASES:
            now = next(r["skill"] for r in load_routes() if r["id"] == SKILL_ALIASES[check_skill])
            merged_note = f" ({check_skill} was merged into {now}; dispatch {now} with route {SKILL_ALIASES[check_skill]})"
        raise ValueError(f"Dispatch rejected: requested {check_skill}, routed {skill}{merged_note}")
    requested_strategy = bool(re.search(ACTION + r"\b[^.;!?]*\bstrateg(?:y|ies)\b", outcome_text))
    scope = task_scope or ("strategy" if requested_strategy
                           else "focused" if re.search(r"\b(explain|what is|what does|why)\b", outcome_text)
                           else "execution" if re.search(r"\b(ad copy|content calendar|paid social|social campaign)\b", outcome_text)
                           else "strategy" if metadata.get("strategy_stage_prerequisites")
                           else "focused")
    artifacts = selected.get("artifacts", metadata.get("artifacts", []))
    # Strategy-capable modes return only the focused/execution deliverable outside strategy scope.
    if scope != "strategy" and (skill, selected.get("mode", "default")) in {
            ("positioning-gtm", "gtm"), ("marketing", "strategy"), ("marketing", "social")}:
        artifacts = ["requested deliverable only; preserve existing strategy" if scope == "execution" else "focused answer and material evidence limits"]
    packet = {
        "route_id": selected["id"],
        "skill": skill,
        "mode": selected.get("mode", "default"),
        "task_scope": scope,
        "matched": selected.get("matched", []),
        "forbidden_skills": selected.get("forbidden", []),
        "ask_question": skill == "business-strategist",
        "reason": reason,
        "prerequisites": metadata.get("prerequisites", []),
        "required_references": checked_references(metadata, CATALOG_PATH.parent.parent),
        "expected_artifacts": artifacts,
        "side_effect": metadata.get("side_effect", "unknown"),
        "estimated_cost": metadata.get("cost", "unknown"),
    }
    if former_skill and selected["id"] == SKILL_ALIASES[former_skill]:
        packet["alias_note"] = (f"{former_skill} was merged into {skill}; this request uses route "
                                f"{selected['id']} (mode {packet['mode']}).")
    module_name, module_reference = module_contract(skill)
    if module_name:
        packet['module'] = module_name
        packet['module_reference'] = module_reference
        modules = json.loads(CATALOG_PATH.read_text(encoding='utf-8')).get('modules', {})
        packet['quality_reference'] = modules[module_name].get('quality_reference')
        # Module guidance has its own packet field; required_references remains skill/mode scoped.
        checked_references({'required_references': [module_reference]}, CATALOG_PATH.parent.parent)
    else:
        packet['specialist_owner'] = specialist_owner(skill)
    design = skill.startswith('brand-') and selected['id'] not in WEBSITE_HELPER_ROUTES
    # Channel validation is a pre-production research verdict, so it keeps the Business destination it had as
    # social-media-idea-validator; the other marketing modes write to the Marketing workstream.
    marketing = (skill in {'earned-media-builder', 'marketing-campaign-operator'}
                 or (skill == 'marketing' and selected.get('mode') != 'channel-validation'))
    descriptive_campaign = skill == 'marketing-campaign-operator' and selected.get('mode') in {'import','connections'}
    # Inside a project, brand, website and marketing work belongs to the business case and is gated;
    # independent design work is an explicit choice (standalone: true / --entry-mode standalone).
    gated_design = design and bool(selected.get('requires_pain_gate'))
    default_entry_mode = 'business_linked' if (marketing or gated_design) and project else 'standalone'
    if entry_mode is None:
        entry_mode = default_entry_mode
    if entry_mode not in {'standalone', 'business_linked'}:
        raise ValueError('entry_mode must be standalone or business_linked')
    umbrella = ROOT / 'projects' / project if project else None
    destination_name = 'website' if 'website' in skill else ('marketing' if marketing else 'branding')
    subproject = subprojects.canonical_name(subproject)
    if subproject:
        if subproject not in subprojects.PATHS:
            raise ValueError('unknown subproject')
        if design and subproject not in {'branding', 'website', 'others'}:
            raise ValueError('design work belongs to Branding or Digital Assets')
        if marketing and subproject not in {'business', 'marketing'}:
            raise ValueError('marketing work belongs to Business or Marketing')
        if not design and not marketing and subproject != 'business':
            raise ValueError('this specialist belongs to Business')
        destination_name = subproject
    if design or marketing:
        packet['entry_mode'] = entry_mode
        packet['default_entry_mode'] = default_entry_mode
        if entry_mode == 'standalone' and standalone_reason.strip():
            packet['standalone_reason'] = standalone_reason.strip()
        packet['subproject'] = destination_name
        if umbrella:
            owner = cases.locate_publication(umbrella)
            if owner:
                cases.read_project(owner)
            destination = subprojects.path(umbrella, destination_name) if subprojects.is_umbrella(umbrella) else umbrella / {'website':'web-site', 'branding':'branding', 'marketing':'marketing', 'others':'digital-assets'}[destination_name]
            packet['output_root'] = str(destination)
            if marketing and subprojects.is_umbrella(umbrella):
                if not (destination / 'workstream.json').is_file():
                    packet['marketing_workstream'] = {'status': 'not_initialized', 'valid_for_use': False,
                                                      'stale_bindings': [], 'path': str(destination / 'workstream.json')}
                else:
                    state = subprojects.validate_marketing_workstream(umbrella)
                    packet['marketing_workstream'] = {k: state[k] for k in
                        ('path', 'revision', 'status', 'stale_bindings', 'valid_for_use')}
                    packet['marketing_workstream']['brief'] = state['state']['brief']
                    packet['marketing_workstream']['artifact_refs'] = state['state']['artifact_refs']
                    packet['marketing_workstream']['imported_decisions'] = state['state']['imported_decisions']
                    if not state['valid_for_use'] and not descriptive_campaign:
                        packet.update(gate_blocked=True, gate='marketing_workstream_review', first_skill=skill,
                                      reason='Marketing workstream inputs changed or need review: ' + '; '.join(state['stale_bindings']))
                        return packet

        if descriptive_campaign:
            packet.update(read_only_preview=True, current_recommendation_allowed=False,
                          canonical_publication_allowed=False, requires_pain_gate=False,
                          required_stages=[], input_contract=['selected project/campaign', 'aggregate inputs; no strategy consumption'])
            packet['expected_artifacts'] = ['private data_report_only preview or secret-free connection validation']
            packet['preview_root'] = str(ROOT / '.marketing-runtime' / project) if project else 'explicit selected project required at execution'
            return packet
        if entry_mode == 'standalone' and design:
            if case_id:
                raise ValueError('standalone design does not consume a business case; use business_linked for a case handoff')
            packet['prerequisites'] = ['Own brief and applicable design/asset approvals; no prior research required']
            packet['input_contract'] = ['requested scope', 'own brief', 'explicitly supplied optional handoffs']
            return packet
        if entry_mode == 'standalone' and marketing:
            if case_id:
                raise ValueError('standalone marketing does not consume a business case; use business_linked for venture marketing')
            if project and not standalone_brief.strip():
                raise ValueError('standalone marketing inside a project requires --standalone-brief; otherwise use business_linked')
            packet['prerequisites'] = ['Supplied established-business brief/position and requested marketing scope; no Business research workspace required']
            packet['input_contract'] = ['supplied business brief', 'approved positioning/claims', 'marketing objective', 'optional evidence bindings']
            packet['supplied_brief'] = standalone_brief.strip() if standalone_brief.strip() else 'provided in user request'
            packet['requires_pain_gate'] = False
            packet['required_stages'] = []
            packet.pop('case_context', None)
            return packet
    if selected.get('mode') in {'appraisal', 'insights', 'case_plan'}:
        packet['expected_artifacts'] = metadata['artifacts']
    project_root = subprojects.business(umbrella) if project else None
    modern = bool(project_root and (project_root / cases.PROJECT).is_file() and cases.load(project_root / cases.PROJECT).get('layout_version') == 2)
    commitment = bool(selected.get('requires_pain_gate') or (scope == 'strategy' and metadata.get('strategy_stage_prerequisites')))
    smoke_card = way_in = ''
    if modern and selected['id'] == 'validation-page':
        # A disclosed test page is a way to find out, not a commitment: an approved card opens it for its own case only.
        smoke_card, _, note = _smoke_test_state(project_root, case_id)
        if smoke_card:
            commitment = False
            packet['experiment_card'] = smoke_card
            packet['reason'] += f'; card {smoke_card} covers only this test page{note}'
    if project and commitment and not modern and ((project_root / cases.PROJECT).exists() or (project_root / PAIN_GATE_MANIFEST_REL).exists()):
        packet.update(gate_blocked=True, gate='migration_required', first_skill=skill,
                      reason=reason + '; new execution requires explicit case-layout migration')
        return packet
    if selected.get('mode') in {'appraisal', 'insights', 'case_plan'} and project and not modern:
        raise ValueError('case work requires a versioned project and registered case; migrate explicitly')
    if selected.get('mode') in {'appraisal', 'insights', 'case_plan'} and not project:
        packet.update(gate_blocked=True, gate='case_scope_required', first_skill=skill)
    if case_id and not modern:
        if project and not umbrella.exists():
            raise ValueError(f'no project at projects/{project}: create it and register the case first with '
                             f'`python3 scripts/evidence_scout/init_project.py --project "<name>" '
                             f'--workspace projects/{project} --case {case_id}`')
        raise ValueError('case mode requires explicit migration')
    if modern:
        project_state = cases.read_project(project_root)
        if commitment and not case_id:
            case_id = (project_state.get('selection') or {}).get('case_id', '')
        if commitment:
            # A founder who asks for a landing page for the smoke test reaches website-build, which stays blocked.
            if selected['id'] == 'validation-page' or (
                    selected['id'] == 'website-build' and any(_smoke_test_state(project_root, case_id)[:2])):
                way_in = _smoke_test_way_in(project, project_root, case_id)
            try:
                execution = cases.binding(project_root, case_id)
            except ValueError as exc:
                if 'not selected' not in str(exc):
                    if way_in:
                        raise ValueError(f'{exc}{way_in}') from exc
                    raise
                opener, decliner = cases.gate_commands(f'projects/{project}', case_id or '<id>')
                raise ValueError(f'{exc}: only on an explicit founder choice, after the case was argued, run `python3 scripts/case_workspace.py '
                                 f'select --workspace projects/{project} --case {case_id or "<id>"} --configuration '
                                 f'"<chosen scope>" --decision-id <id> --reason "<founder decision>" --gate-round R-00N`. '
                                 f'Get R-00N with `{opener}` or `{decliner}`; then route again{way_in}') from exc
            if design:
                plan_path = project_root / 'strategy/strategy-plan.json'
                if not plan_path.is_file():
                    packet.update(gate_blocked=True, gate='strategy_plan_required', first_skill='positioning-gtm',
                                  missing_artifact='strategy/strategy-plan.json',
                                  reason=reason + '; business-linked design needs the selected strategy plan, which is missing: '
                                  'strategy/strategy-plan.json; run positioning-gtm (route gtm-strategy) first' + way_in)
                    return packet
                try:
                    cases.check_plan(project_root, cases.load(plan_path))
                except ValueError as exc:
                    if way_in:
                        raise ValueError(f'{exc}{way_in}') from exc
                    raise
        else:
            execution = None
        scope_root = cases.resolve(project_root, case_id)
        cm = cases.case_manifest(project_root, case_id) if case_id else {}
        if selected.get('mode') in {'appraisal', 'insights', 'case_plan'}:
            if not case_id:
                raise ValueError('case work requires a registered case')
        if selected.get('mode') in {'appraisal', 'case_plan'}:
            try:
                from scripts.evidence_scout.validate_research_completion import initial_case_evidence
            except ModuleNotFoundError:
                from evidence_scout.validate_research_completion import initial_case_evidence
            evidence = initial_case_evidence(project_root, case_id, cm.get('source_bindings', []))
            if evidence['status'] != 'eligible':
                packet.update(gate_blocked=True, gate='initial_research', first_skill='evidence-scout',
                              missing_initial_research=evidence['missing'], checked_research_runs=evidence.get('checked_runs', []))
        packet['case_context'] = {'project_root': str(project_root), 'case_id': case_id, 'layout_version': 2,
                                  'output_root': str(scope_root), 'assessment_revision': cm.get('assessment_revision'),
                                  'manifest_revision': cm.get('manifest_revision'),
                                  'selection_generation': project_state['selection_generation'], 'execution_binding': execution,
                                  'current_concept': str(scope_root / ('case_insights.md' if (scope_root / 'case_insights.md').is_file() else 'README.md')),
                                  'source_bindings': cm.get('source_bindings', []),
                                  'open_blockers': cm.get('open_blockers', []), 'input_contract': metadata.get('inputs', []),
                                  'output_owner': metadata.get('output_owner', skill)}
        if skill == 'startup-business-builder' and selected.get('mode') != 'case_plan':
            packet['output_root'] = str(project_root / 'strategy')
            packet['case_context']['output_root'] = packet['output_root']
            packet['case_context']['requested_sections'] = list(cases.PLAN_SECTIONS)
        elif design or marketing:
            packet['case_context']['output_root'] = packet['output_root']
        else:
            packet['output_root'] = str(scope_root)
        packet['case_context']['input_documents'] = {name: str(scope_root / name) for name in ('case_insights.md', 'README.md', 'feasibility.md', 'business-case.md', 'business-plan.md', 'business-plan.json', 'economics.json') if (scope_root / name).is_file()}
        if case_id:
            try:
                from scripts.validate_case_insights import current_status
            except ModuleNotFoundError:
                from validate_case_insights import current_status
            packet['case_context']['insights_status'] = current_status(project_root, case_id)
        if selected.get('mode') == 'case_plan' and packet['case_context']['insights_status'].get('status') != 'current':
            packet.update(gate_blocked=True, gate='case_insights_current', first_skill='opportunity-risk-designer')
        if skill == 'startup-business-builder':
            packet['required_references'] = list(dict.fromkeys(packet['required_references'] + checked_references({'required_references': ['references/case-assessment.md']}, CATALOG_PATH.parent.parent)))
    required_stages = metadata.get("strategy_stage_prerequisites", []) if scope == "strategy" else []
    if project and required_stages:
        _, manifest_path = pain_gate_state(project, case_id)
        missing = missing_strategy_stages(manifest_path, required_stages)
        packet["required_stages"] = required_stages
        packet["missing_stages"] = missing
        if missing:
            packet.update(gate_blocked=True, gate="strategy_prerequisites", first_skill={
                "intake": "idea-grill", "segment_selection": "idea-grill",
                "customer_profile": "idea-grill", "problem_validation": "evidence-scout",
                "opportunity_risk": "opportunity-risk-designer",
                "operator_playbook": "precedent-research",
            }[missing[0]])
            packet["reason"] += "; incomplete strategy prerequisites: " + ", ".join(missing)
            if override_gate:
                if manifest_path is None:
                    raise ValueError("Cannot audit gate override: research manifest is missing")
                if modern and not set(missing).issubset(override_stages or []):
                    raise ValueError('Override must explicitly name every missing evidence stage: pass '
                                     + ' '.join(f'--override-stage {m}' for m in missing))
                overrides.append((manifest_path, selected["id"]))
                packet.update(gate_blocked=False, gate_override=True)
    if project and selected.get("requires_pain_gate") and not smoke_card:
        passed, manifest_path = pain_gate_state(project, case_id)
        if not passed:
            packet["gate_blocked"] = True
            packet["gate"] = "pain_first"
            packet["first_skill"] = "idea-grill"
            packet["gate_concepts"] = PAIN_GATE_CONCEPTS
            packet["reason"] = (
                reason
                + "; pain-first gate: problem_validation not passed for project "
                + project
                + " — establish customer segment, customer journey, and pain points with web-searched evidence first"
                + way_in
            )
            if override_gate:
                if modern and 'problem_validation' not in (override_stages or []):
                    raise ValueError('Override must explicitly name problem_validation')
                if manifest_path is None:
                    raise ValueError("Cannot audit gate override: research manifest is missing")
                if not packet.get("gate_override"):
                    overrides.append((manifest_path, selected["id"]))
                packet["gate_blocked"] = False
                packet["gate_override"] = True
    return packet


def _locked_route_request(request: str, **kwargs) -> dict[str, Any]:
    project = kwargs.get('project', '')
    if project:
        check_project_slug(project)
        root = ROOT / 'projects' / project
        if (root / cases.PENDING).exists():
            raise ValueError('pending publication: recover before dispatch')
        if (root / cases.PROJECT).is_file() and cases.load(root / cases.PROJECT).get('layout_version') in {2, 3}:
            with cases.project_lock(root):
                cases.read_project(root)
                business = subprojects.business(root)
                if business != root and (business / cases.PROJECT).exists():
                    with cases.project_lock(business):
                        return _route_request(request, **kwargs)
                return _route_request(request, **kwargs)
    return _route_request(request, **kwargs)


INLINE_REFERENCE_WORDS = 1500


def _attach_reference_text(packet: dict[str, Any], root: Path) -> dict[str, Any]:
    """Inline short required references; always report per-reference word counts."""
    refs = packet.get('required_references') or []
    if not refs:
        return packet
    texts = {r: (root / r).read_text(encoding='utf-8') for r in refs}
    words = {r: len(t.split()) for r, t in texts.items()}
    packet['required_reference_words'] = words
    if sum(words.values()) <= INLINE_REFERENCE_WORDS:
        packet['reference_text'] = '\n\n'.join(f'--- {r} ---\n{t.strip()}' for r, t in texts.items())
    return packet


def route_request(request: str, **kwargs) -> dict[str, Any]:
    packet = _locked_route_request(request, **kwargs)
    return _attach_reference_text(packet, CATALOG_PATH.parent.parent)


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == 'status':
        try:
            from scripts import case_status
        except ModuleNotFoundError:
            import case_status
        return case_status.main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--intent", help="Explicit route ID when the caller has already classified intent.")
    parser.add_argument("--task-scope", choices=["focused", "execution", "strategy"], default="")
    parser.add_argument("--continue-workspace", action="store_true")
    parser.add_argument("--project", default="", help="Project slug; enforces the pain-first gate on routes that require it.")
    parser.add_argument("--case", default="", help="Registered research case; execution resolves the selected case.")
    parser.add_argument('--entry-mode', choices=['standalone', 'business_linked'], default=None, help='Inside a project, gated brand/website routes and marketing default to business-linked; ungated brand research and work outside a project default to standalone. Use standalone only when the user asks for work independent of the business case.')
    parser.add_argument('--standalone-reason', default='', help="The user's words asking for work independent of the business case; required from agent envelopes inside a project.")
    parser.add_argument('--standalone-brief', default='', help='Required when starting independent Marketing inside a project that also contains Business work.')
    parser.add_argument('--subproject', choices=[*subprojects.PATHS, 'business-analysis'], default='')
    parser.add_argument("--check-skill", default="", help="Reject dispatch unless this skill matches the selected route; blocked gates exit 2.")
    parser.add_argument("--override-gate", action="store_true", help="Record an explicit user override and dispatch despite a blocked pain-first gate.")
    parser.add_argument('--override-stage', action='append', default=[], help='Explicitly named evidence prerequisite; case mode only.')
    args = parser.parse_args()
    manifest = None
    if args.manifest:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    try:
        packet = route_request(args.request, intent=args.intent or "", active_manifest=manifest,
                               task_scope=args.task_scope, continue_workspace=args.continue_workspace,
                               project=args.project, case_id=args.case, entry_mode=args.entry_mode, standalone_brief=args.standalone_brief, standalone_reason=args.standalone_reason, subproject=args.subproject, override_gate=args.override_gate, override_stages=args.override_stage, check_skill=args.check_skill)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(packet, indent=2, sort_keys=True))
    return 2 if packet.get("gate_blocked") else 0


if __name__ == "__main__":
    raise SystemExit(main())
