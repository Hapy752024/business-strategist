#!/usr/bin/env python3
"""Claude skill-dispatch adapter. Recompute policy; never trust a saved route packet.

Covers Skill and UserPromptExpansion, not arbitrary shell/file access.
"""
from __future__ import annotations

import json
import hashlib
import sys
from datetime import date
from pathlib import Path

try:
    from scripts.route_workflow import SKILL_ALIASES, infer_mode, load_catalog, load_routes, co_matched_routes, route_request
except ModuleNotFoundError:
    from route_workflow import SKILL_ALIASES, infer_mode, load_catalog, load_routes, co_matched_routes, route_request

ROOT = Path(__file__).resolve().parents[1]
# A plugin name can never contain a NUL, so a missing or malformed manifest strips nothing.
NO_PLUGIN = '\0'


def plugin_name(root: Path = ROOT) -> str:
    try:
        name = json.loads((root / '.claude-plugin' / 'plugin.json').read_text(encoding='utf-8'))['name']
    except (OSError, ValueError, TypeError, KeyError):
        return NO_PLUGIN
    return name if isinstance(name, str) and name.strip() else NO_PLUGIN


PLUGIN_NAME = plugin_name()


def repository_skill_name(name: object) -> object:
    """Strip this repository's own plugin namespace (``<plugin>:skill``); other namespaces stay foreign."""
    prefix = PLUGIN_NAME + ':'  # NO_PLUGIN + ':' never prefixes a real skill name
    return name[len(prefix):] if isinstance(name, str) and name.startswith(prefix) else name


def check_dispatch(event: dict) -> dict:
    expansion = event.get('hook_event_name') == 'UserPromptExpansion'
    tool_input = event.get('tool_input', {})
    if not expansion and event.get('tool_name') != 'Skill':
        return {}
    name = repository_skill_name(event.get('command_name', '') if expansion else tool_input.get('skill', ''))
    # A merged-away skill name is denied with its replacement instead of passing through as a foreign skill.
    if name in SKILL_ALIASES:
        route_id = SKILL_ALIASES[name]
        now = next(r['skill'] for r in load_routes() if r['id'] == route_id)
        raise ValueError(f'{name} was merged into {now}; dispatch {now} with route {route_id} '
                         f'(JSON envelope intent "{route_id}"). See references/runtime-routing.md.')
    # Foreign plugin skills belong to their own router; do not hijack them.
    if name not in load_catalog():
        if isinstance(name, str) and '/' not in name and (ROOT / '.agents/skills' / name / 'SKILL.md').is_file():
            raise ValueError('Installed repository skill is missing from the catalog')
        return {}
    if name == 'business-strategist':
        return {}
    args = event.get('command_args', '') if expansion else tool_input.get('args', '')
    text = args.strip() if isinstance(args, str) else ''
    parse_error = ''
    try:
        envelope = json.loads(text) if text else None
    except json.JSONDecodeError as exc:
        envelope = None
        parse_error = str(exc)
    if not isinstance(envelope, dict) or not isinstance(envelope.get('route'), dict):
        # Only text that does not look like JSON is bare input; anything else is a failed envelope.
        looks_like_json = text[:1] in ('{', '[') or envelope is not None
        envelope = None if looks_like_json else bare_envelope(name, args, event)
        if envelope is None:
            prefix = f'Malformed JSON route envelope ({parse_error}). ' if parse_error and looks_like_json else ''
            raise ValueError(prefix + envelope_hint(name, args if isinstance(args, str) else ''))
    route = envelope['route']
    for key in ('request', 'intent', 'task_scope'):
        if not isinstance(route.get(key), str) or not route[key].strip():
            raise ValueError(f'Route requires a nonempty {key}')
    if route['task_scope'] not in {'focused', 'execution', 'strategy'}:
        raise ValueError('Invalid task_scope')
    project = route.get('project', '')
    if not isinstance(project, str):
        raise ValueError('Project must be a slug')
    case_id = route.get('case', '')
    if not isinstance(case_id, str):
        raise ValueError('Case must be a registered identifier')
    standalone = route.get('standalone', False)
    if type(standalone) is not bool or not (project or standalone):
        raise ValueError('Declare a project slug or standalone=true')
    # Context may strengthen the caller's declaration, never silently weaken it.
    cwd = Path(event.get('cwd', str(ROOT))).resolve()
    workspace_slug = cwd_workspace(event)
    if workspace_slug:
        parts = (workspace_slug,)
        if project and project != parts[0]:
            raise ValueError('Route project conflicts with the current business workspace')
        has_independent_marketing_brief = (name == 'marketing'
                                           and isinstance(route.get('standalone_brief'), str)
                                           and bool(route.get('standalone_brief').strip()))
        if standalone and not name.startswith('brand-') and not has_independent_marketing_brief:
            raise ValueError('Standalone bypass within a business workspace is limited to independent design work')
        project = parts[0]
    if type(route.get('override_gate', False)) is not bool:
        raise ValueError('override_gate must be boolean')
    task = envelope.get('input', route['request'])
    if not isinstance(task, str):
        raise ValueError('Specialist input must be text')
    override_id = ''
    override_reason = ''
    if route.get('override_gate'):
        # The envelope is agent-authored: an override is honoured only with the user's own words as the reason,
        # and it is recorded as source=agent_envelope so audits can tell it from a founder's CLI --override-gate.
        reason = route.get('override_reason')
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("override_gate requires a nonempty override_reason quoting the user's explicit override")
        override_reason = reason.strip()
        if not isinstance(event.get('session_id'), str) or not event['session_id']:
            raise ValueError('Audited override requires a session ID')
        override_id = hashlib.sha256((event['session_id'] + ':' + str(event.get('tool_use_id', args))).encode()).hexdigest()
    entry_mode = route.get('entry_mode')
    if entry_mode is None and 'standalone' in route:
        entry_mode = 'standalone' if route['standalone'] else 'business_linked'
    standalone_reason = route.get('standalone_reason', '')
    if not isinstance(standalone_reason, str):
        raise ValueError('standalone_reason must be text')
    packet = route_request(route['request'], intent=route['intent'], task_scope=route['task_scope'],
                           project=project, case_id=case_id, entry_mode=entry_mode, standalone_brief=route.get('standalone_brief', ''),
                           standalone_reason=standalone_reason, subproject=route.get('subproject', ''), override_gate=route.get('override_gate', False), override_stages=route.get('override_stages', []), check_skill=name, override_id=override_id,
                           override_source='agent_envelope', override_reason=override_reason)
    if packet.get('gate_blocked'):
        raise ValueError(packet['reason'])
    if entry_mode == 'standalone' and packet.get('default_entry_mode') == 'business_linked':
        # The envelope is agent-authored: leaving the gated business-linked default needs the user's own words,
        # carried in the packet as the audit record (mirrors override_reason).
        if not standalone_reason.strip():
            raise ValueError("standalone inside a project requires a nonempty standalone_reason quoting the user's request "
                             "for work independent of the business case; otherwise drop standalone and route business_linked")
        packet.update(entry_mode='standalone', standalone_reason=standalone_reason.strip(), standalone_source='agent_envelope')
    if isinstance(event.get('session_id'), str) and event['session_id'] and project:
        hooks_dir = Path(__file__).resolve().parents[1] / '.claude/hooks'
        sys.path.insert(0, str(hooks_dir))
        from compaction_state import active_workspace, load_state, resume_path, write_state
        module = packet.get('module') or 'business'
        case_context = packet.get('case_context') or {}
        selected_case = case_context.get('case_id') or case_id or None
        workspace = active_workspace(ROOT, str(cwd), selected_project=project,
                                     selected_module=module, selected_case=selected_case)
        checkpoint_path = resume_path(ROOT, event['session_id'])
        checkpoint = load_state(checkpoint_path, event['session_id']) or {'schema_version': 1, 'session_id': event['session_id']}
        checkpoint['active_selection'] = {'project': project, 'module': module,
            'case': selected_case, 'run': None, 'request': route['request'][:2000]}
        if workspace is not None:
            checkpoint['workspace'] = workspace
        checkpoint['compact_summary'] = ''
        write_state(checkpoint_path, checkpoint)
    context = 'Route checked against current policy: ' + json.dumps(packet, sort_keys=True)
    extra = sparring_text(packet)
    context += '\n' + extra if extra else ''
    if expansion:
        return {'additionalContext': context}
    output = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'additionalContext': context}}
    # Pass the actual task to the specialist, not our routing envelope.
    output['hookSpecificOutput']['updatedInput'] = {**tool_input, 'args': task}
    # No permissionDecision=allow: normal permission checks still run.
    return output


def sparring_text(packet: dict, today: date | None = None) -> str:
    """One line of sparring status for the case the router resolved; '' without one. Never raises, never locks."""
    context = packet.get('case_context')
    case_id = context.get('case_id') if isinstance(context, dict) else ''
    if not case_id or not isinstance(case_id, str):
        return ''
    head = f'Sparring for case {case_id}: '
    try:
        from scripts import sparring
        log = sparring.load_log(Path(context['project_root']) / 'cases' / case_id / sparring.LOG, case_id)
        today = today or date.today()
        gates = [r['status'] for r in log['rounds'] if r['kind'] == 'gate']
        rounds = (sum(r['kind'] == 'prediction' and r['status'] == 'open' for r in log['rounds'])
                  + (bool(gates) and gates[-1] in ('open', 'revealed')))  # a newer gate round settles the earlier ones
        due = sum(c['status'] == 'open' and date.fromisoformat(c['due']) <= today for c in log['commitments'])
    except Exception:
        return head + 'the sparring log is unreadable, so counts are unknown. Tell the founder; dispatch continues.'
    return (head + f'{rounds} open round{"" if rounds == 1 else "s"}, {due} due commitment{"" if due == 1 else "s"}. '
            'Search the web before asking or judging, and save the output under market_research/. '
            'Record predictions and arguments with scripts/sparring.py; reveal needs those saved files.')


def cwd_workspace(event: dict) -> str:
    """Slug of the business workspace containing the event cwd, or ''."""
    try:
        parts = Path(event.get('cwd', str(ROOT))).resolve().relative_to(ROOT / 'projects').parts
    except ValueError:
        return ''
    if parts and ((ROOT / 'projects' / parts[0] / 'market_research/manifest.json').is_file()
                  or (ROOT / 'projects' / parts[0] / 'project-manifest.json').is_file()):
        return parts[0]
    return ''


def single_mode_routes() -> dict[str, str]:
    """Map skill -> route ID for skills that exactly one route targets."""
    routes = load_routes()
    counts: dict[str, int] = {}
    for route in routes:
        counts[route['skill']] = counts.get(route['skill'], 0) + 1
    return {route['skill']: route['id'] for route in routes if counts[route['skill']] == 1}


def bare_envelope(skill: str, args: object, event: dict) -> dict | None:
    """Synthesize a route envelope for plain-text calls.

    The route is the skill's only route, or the one infer_mode picks from the text;
    otherwise None (envelope required). The synthesized route still goes through
    route_request, so pain-first gating applies. Inside a business workspace the
    project is taken from cwd so the gate cannot be skipped.
    """
    if not isinstance(args, str) or not args.strip():
        return None
    route_id = single_mode_routes().get(skill) or infer_mode(skill, args)[0]
    if route_id is None:
        return None
    route = {'request': args, 'intent': route_id, 'task_scope': 'focused'}
    slug = cwd_workspace(event)
    if slug:
        route['project'] = slug
    else:
        # Without a workspace the gate cannot run, so a request naming any gated route (the inferred one, or a
        # co-matched route the router would gate too: same matcher and shadowing) needs an explicit envelope.
        spec = next(r for r in load_routes() if r['id'] == route_id)
        if any(_gated(candidate) for candidate in [spec, *co_matched_routes(args, route_id)]):
            return None
        route['standalone'] = True
    return {'route': route, 'input': args}


def _gated(route: dict) -> bool:
    """True for a route with a pain gate or strategy-stage prerequisites (a merged skill keeps per-mode ones)."""
    metadata = load_catalog().get(route['skill'], {})
    metadata = {**metadata, **metadata.get('modes', {}).get(route.get('mode', 'default'), {})}
    return bool(route.get('requires_pain_gate') or metadata.get('strategy_stage_prerequisites'))


def envelope_hint(skill: str, raw_args: str) -> str:
    request = raw_args.strip().replace('"', "'")[:160] or '<one-sentence request>'
    template = ('{"route": {"request": "%s", "intent": "%s", "task_scope": "focused|execution|strategy", '
                '"project": "<slug>" | "standalone": true}, "input": "<specialist brief>"}') % (request, skill)
    _, candidates = infer_mode(skill, raw_args)
    routes = {r['id']: r for r in load_routes()}
    options = '; '.join(f"{rid}: {(routes[rid].get('match') or ['no match phrase'])[0]}" for rid in candidates)
    modes = f' Mode not inferred from the text; candidate route IDs (use one as intent): {options}.' if len(candidates) > 1 else ''
    return ('Repository skill dispatch needs a JSON route envelope in args here (plain text works only when one mode '
            'is inferred, and gated routes need a project workspace as cwd).' + modes
            + ' Re-invoke the skill with: ' + template + ' . See references/runtime-routing.md.')


def main() -> int:
    event = {}
    try:
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            raise ValueError('Hook input must be an object')
        result = check_dispatch(event)
    except Exception as exc:
        # Hook exceptions must not become a non-blocking host error.
        message = f'Skill route rejected: {type(exc).__name__}: {exc}'
        if isinstance(event, dict) and event.get('hook_event_name') == 'UserPromptExpansion':
            print(json.dumps({'decision': 'block', 'reason': message}))
        else:
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse',
                              'permissionDecision': 'deny', 'permissionDecisionReason': message}}))
        return 0
    print(json.dumps(result))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
