"""Versioned case state and recoverable local publication. No external side effects.

Callers must use the checked router and purpose-specific publishers. Direct Python
or filesystem access is not a security sandbox. One project lock serializes
metadata commits; immutable research runs may be collected concurrently.
"""
from __future__ import annotations

import argparse
import calendar
import copy
import fcntl
import hashlib
import json
import os
import re
import shlex
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager, nullcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
VERSION = 2
PROJECT = 'project-manifest.json'
PENDING = 'history/pending.json'
ASSESSMENT_FILES = {'README.md', 'case_insights.md', 'feasibility.md', 'business-case.md', 'business-plan.md', 'business-plan.json', 'economics.json', 'numeric-claims.json'}


def initial_insights(title):
    """Honest reader-facing empty state; publication remains an unreviewed draft."""
    date = now()[:10]
    return (f'# {title}\nLast updated: {date}\n\n'
            '## Executive assessment\nThis case has not yet been assessed.\n\n'
            '## Customer and problem\nThe target customer and pain are not established.\n\n'
            '## Market and demand\nMarket size and demand are not established.\n\n'
            '## Alternatives and competitive position\nAlternatives have not been assessed.\n\n'
            '## Business potential and feasibility\nCommercial and delivery feasibility have not been assessed.\n\n'
            '## Risks, conflicting evidence and open questions\nThe main uncertainties depend on initial research.\n\n'
            '## Recommended next decisions\nInvestigate the target customer, journey and pain.\n\n'
            '## What would change this recommendation\nNot checked. No assumptions have been tested yet.\n\n'
            '## What we could not check\n- Not checked: no research has run for this case.\n\n'
            '## Sources\nNo research sources have been reviewed for this case.\n')


def pending_insights(text):
    notice = '**Assessment update pending:** New information has not yet been integrated into this case assessment.\n\n'
    if notice in text:
        return text
    lines = text.split('\n', 1)
    if len(lines) != 2:
        return notice + text
    return lines[0] + '\n\n' + notice + lines[1].lstrip('\n')


REGISTER = 'assumptions.json'


def empty_register(case_id):
    return {'schema_version': 1, 'case_id': case_id, 'revision': 1, 'updated_at': now(),
            'entries': [], 'riskiest': []}


def assumption_register(root, case_id):
    """Current assumption register; FileNotFoundError when the case has not adopted one."""
    path = resolve(root, case_id) / REGISTER
    return json.loads(path.read_text())


def register_adopted(root, case_id):
    if (resolve(root, case_id) / REGISTER).is_file():
        return True
    return case_manifest(root, case_id).get('insights', {}).get('contract_version', 1) >= 3


def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', value):
        raise ValueError('invalid case/decision identifier')
    return value


def encoded(value):
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + '\n'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe(root, relative):
    root = Path(root).absolute()
    p = Path(relative)
    if p.is_absolute() or not p.parts or any(x in {'.', '..'} for x in p.parts):
        raise ValueError('path must be project-relative without traversal')
    candidate = root / p
    for parent in [root, *candidate.parents, candidate]:
        if parent.is_symlink():
            raise ValueError('Project paths must not be symlinks')
    if not candidate.resolve().is_relative_to(root.resolve()):
        raise ValueError('path escapes project')
    return candidate


def atomic(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = data.encode() if isinstance(data, str) else data
    fd, name = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _migration_identity(root):
    candidate = Path(root).absolute()
    projects_root = ROOT / 'projects'
    if not candidate.is_relative_to(projects_root):
        return None
    parts = candidate.relative_to(projects_root).parts
    return parts[0] if parts and not parts[0].startswith('_') else None


@contextmanager
def migration_guard(root):
    project_id = _migration_identity(root)
    if not project_id:
        yield
        return
    try:
        from scripts import layout_migration
    except ModuleNotFoundError:
        try:
            import layout_migration
        except ModuleNotFoundError as exc:
            raise ValueError('migration coordination is unavailable; refusing project access') from exc
    if layout_migration.permitted(project_id):
        yield
        return
    with layout_migration.lock(project_id):
        layout_migration.assert_available(project_id)
        yield


@contextmanager
def project_lock(root):
    root = Path(root)
    with migration_guard(root):
        path = safe(root, 'project.lock')
        root.mkdir(parents=True, exist_ok=True)
        with path.open('a+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)


def load(path):
    return json.loads(Path(path).read_text())


def _read_project(root, *, allow_pending=False, allow_legacy=False):
    if not allow_pending and safe(root, PENDING).exists():
        raise ValueError('pending publication: recover before using current state')
    path = safe(root, PROJECT)
    m = load(path) if path.exists() else ({'schema_version': '1.0', 'slug': Path(root).name,
        'project_id': Path(root).name, 'manifest_revision': 0, 'created_at': now(), 'updated_at': now(),
        'active_track': 'none', 'links': [], 'next_action': 'Review migrated cases.', 'open_blockers': []} if allow_legacy else load(path))
    if not allow_legacy and not (m.get('layout_version') == VERSION or (m.get('layout_version') == 3 and m.get('controller_kind') == 'umbrella')):
        raise ValueError('explicit migration required for case mode')
    return m


def read_project(root, *, allow_pending=False, allow_legacy=False):
    with migration_guard(root):
        return _read_project(root, allow_pending=allow_pending, allow_legacy=allow_legacy)


def locate_publication(path):
    """Find a versioned controller from a scope/run without inferring parent depth."""
    p = Path(path).absolute()
    for root in [p, *p.parents]:
        # A replacement can temporarily remove the controller manifest.  The
        # stable migration journal still identifies this project, so refuse to
        # treat it as an unmanaged destination (and let a caller create one).
        if _migration_identity(root):
            with migration_guard(root):
                return _locate_publication(p)
    return _locate_publication(p)


def _locate_publication(p):
    """Internal scan; caller is responsible for any migration barrier."""
    for root in [p, *p.parents]:
        manifest = root / PROJECT
        if (root / PENDING).exists():
            safe(root, PENDING)
            return root  # includes an interrupted legacy-to-case publication
        if manifest.is_file() and load(manifest).get('layout_version') in {VERSION, 3}:
            safe(root, PROJECT)
            return root
    return None


def locate(path):
    root = locate_publication(path)
    if root and (root / PROJECT).is_file() and load(root / PROJECT).get('controller_kind') == 'umbrella':
        return None
    return root


def resolve(root, case_id='', *, allow_pending=False):
    root = Path(root).absolute()
    m = read_project(root, allow_pending=allow_pending)
    if m.get('controller_kind') == 'umbrella':
        raise ValueError('case operations require the business subproject root')
    if not case_id:
        return root
    identifier(case_id)
    case = m['cases'].get(case_id)
    if not case or case.get('retired'):
        raise ValueError('unknown or retired case')
    if case.get('path') != 'cases/' + case_id:
        raise ValueError('registered path must match its stable case identity')
    return safe(root, case['path'])


def case_manifest(root, case_id):
    root = Path(root).absolute()
    path = safe(root, str((resolve(root, case_id) / 'market_research/manifest.json').relative_to(root)))
    try:
        m = load(path)
    except (ValueError, OSError) as exc:
        raise ValueError('invalid case manifest') from exc
    if (not isinstance(m, dict) or m.get('case_id') != case_id or type(m.get('assessment_revision')) is not int
            or m['assessment_revision'] < 1 or not isinstance(m.get('stages'), dict) or not isinstance(m.get('events'), list)):
        raise ValueError('invalid case manifest')
    return m


def overview(m, root=None, updated_paths=()):
    if m.get('controller_kind') == 'umbrella':
        lines = ['# ' + m.get('title', m['slug']), '',
                 'Start any subproject independently, or explicitly connect their current outputs. No upstream completion is required.', '',
                 '| Subproject | Current outputs |', '|---|---|']
        for name, item in m['subprojects'].items():
            lines.append(f"| {('Business analysis' if name == 'business' else name.title())} | [{item['path']}/]({item['path']}/) |")
        return '\n'.join(lines + ['', 'Business owns researched cases, selection, economics, the business plan and GTM.',
            'Branding and digital assets own their briefs, deliverables and approvals.', '',
            f"[Design and digital publication history](history/evolution.md). Business analysis has its own [decision history]({m.get('subprojects', {}).get('business', {}).get('path', 'business-analysis')}/history/evolution.md).", ''])
    selected = m.get('selection')
    lines = ['# ' + m.get('title', m['slug']), '',
             'Current execution selection: ' + (selected['case_id'] if selected else 'none') + '.', '',
             '| Case | Current assessment | Main uncertainty | Next action | Documents |', '|---|---|---|---|---|']
    for name, entry in m['cases'].items():
        links = []
        for filename in ('feasibility.md', 'business-plan.md'):
            path = entry['path'] + '/' + filename
            exists = path in updated_paths or (root is not None and safe(root, path).is_file())
            if filename == 'business-plan.md' and not exists:
                legacy = entry['path'] + '/business-case.md'
                if legacy in updated_paths or (root is not None and safe(root, legacy).is_file()):
                    links.append(f'[Legacy business case]({legacy})')
                    continue
            links.append(f'[Read]({path})' if exists else 'Not assessed')
        manifest_path = entry['path'] + '/market_research/manifest.json'
        payload = updated_paths.get(manifest_path) if isinstance(updated_paths, dict) else None
        cm = json.loads(payload) if payload else load(safe(root, manifest_path)) if root is not None and safe(root, manifest_path).exists() else {}
        comparison = cm.get('comparison', {})
        review = 'review_required' in cm.get('open_blockers', []) or comparison.get('assessment_revision') != cm.get('assessment_revision')
        clean = lambda text: str(text).replace('|', '\\|').replace('\n', ' ')
        summary = 'Review required — ' + comparison.get('summary', 'reassess this case') if review and comparison else comparison.get('summary', 'Not assessed')
        insight_path = entry['path'] + '/case_insights.md'
        legacy_path = entry['path'] + '/README.md'
        has_insights = insight_path in updated_paths and updated_paths[insight_path] is not None or (root is not None and safe(root, insight_path).is_file() and not (isinstance(updated_paths, dict) and insight_path in updated_paths and updated_paths[insight_path] is None))
        main = f'[Case insights]({insight_path})' if has_insights else f'[Legacy assessment]({legacy_path})' if root is not None and safe(root, legacy_path).is_file() else 'Not assessed'
        if cm.get('insights', {}).get('state') == 'update_pending':
            summary = 'Update pending — ' + summary
        lines.append(f"| {clean(entry['title'])} {'(retired)' if entry.get('retired') else ''} | {clean(summary)} | {clean(comparison.get('principal_uncertainty', 'Unresolved'))} | {clean('Refresh assessment' if review and comparison else comparison.get('next_action', 'Investigate'))} | {main}; feasibility: {links[0]}; business plan: {links[1]} |")
    progress = []
    for name, entry in m['cases'].items():
        manifest_path = entry['path'] + '/market_research/manifest.json'
        payload = updated_paths.get(manifest_path) if isinstance(updated_paths, dict) else None
        cm = json.loads(payload) if payload else load(safe(root, manifest_path)) if root is not None and safe(root, manifest_path).exists() else {}
        k = cm.get('decision_kpis')
        if k:
            progress.append(f"| {entry['title'].replace('|', chr(92) + '|')} | {k['critical_tested']} of {k['critical_assumptions']} | "
                            f"{k['experiments_closed']} of {k['experiments_planned']} | {k['days_since_registration']} |")
    if progress:
        lines += ['', '| Case | Critical assumptions tested | Experiments closed | Days since registration |',
                  '|---|---|---|---|'] + progress
    lines += ['', '[Decision history](history/evolution.md)', '']
    if selected:
        lines += ['Business plan: `strategy/business-plan.md` when assembled and reviewed.', '']
    return '\n'.join(lines)


def initialize(root, title, *, controller_kind='business', project_id=None):
    root = Path(root).absolute()
    safe(root, PROJECT)
    with project_lock(root):
        if (root / PROJECT).exists():
            read_project(root)
            return root
        if (root / 'market_research/manifest.json').exists():
            raise ValueError('explicit migration required; legacy research is preserved')
        m = {'schema_version': '1.0', 'layout_version': VERSION, 'project_id': project_id or root.name,
             'slug': project_id or root.name, 'title': title, 'created_at': now(), 'updated_at': now(),
             'manifest_revision': 0, 'active_track': 'none', 'links': [], 'next_action': 'Investigate cases.',
             'open_blockers': [], 'cases': {}, 'selection': None, 'selection_generation': 0}
        if controller_kind == 'umbrella':
            m.update(layout_version=3, controller_kind='umbrella', subprojects={})
            for key in ('cases', 'selection', 'selection_generation'):
                m.pop(key)
        atomic(root / PROJECT, encoded(m))
        atomic(root / 'README.md', overview(m))
        atomic(root / 'history/evolution.md', '# Project evolution\n\nNo committed decisions.\n')
    return root


def publish(root, outputs, *, expected_revision, decision_id, reason, affected=(),
            project=None, fault=None):
    """Internal publication primitive. Call purpose-specific APIs for authored output."""
    root = Path(root).absolute()
    with project_lock(root):
        return publish_locked(root, outputs, expected_revision=expected_revision,
                              decision_id=decision_id, reason=reason, affected=affected,
                              project=project, fault=fault)


def publish_locked(root, outputs, *, expected_revision, decision_id, reason, affected=(),
                   project=None, fault=None, allow_legacy=False):
    identifier(decision_id)
    if not reason.strip():
        raise ValueError('decision reason required')
    current = read_project(root, allow_legacy=allow_legacy)
    if current['manifest_revision'] != expected_revision:
        raise ValueError('publication revision conflict')
    decision_path = f'history/decisions/{decision_id}.md'
    if safe(root, decision_path).exists():
        raise ValueError('decision identifier already committed')
    changes = {}
    for name, content in outputs.items():
        safe(root, name)
        if name == PROJECT or name.startswith(('history/', 'project.lock')):
            raise ValueError('publication metadata is owned by the publisher')
        if current.get('controller_kind') == 'umbrella' and (name in {'business', 'business-analysis'} or name.startswith(('business/', 'business-analysis/'))):
            raise ValueError('business outputs belong to the business controller')
        changes[name] = content.encode() if isinstance(content, str) else content
    updated = copy.deepcopy(project if project is not None else current)
    updated.update(manifest_revision=expected_revision + 1, updated_at=now(), last_completed_operation_id=decision_id)
    changes['README.md'] = overview(updated, root, changes).encode()
    snapshots = [f'- [{name}](../snapshots/{decision_id}/{name})' for name in changes if safe(root, name).exists()]
    decision = f'# {decision_id}\n\nDate: {now()}\n\nCases: {", ".join(affected) or "project"}\n\n{reason}\n\nPrior versions:\n' + '\n'.join(snapshots) + '\n'
    changes[decision_path] = decision.encode()
    timeline = safe(root, 'history/evolution.md')
    prior_timeline = timeline.read_text() if timeline.exists() else '# Project evolution\n'
    changes['history/evolution.md'] = (prior_timeline + f'\n- [{decision_id}](decisions/{decision_id}.md) — {reason.splitlines()[0]}\n').encode()
    changes[PROJECT] = encoded(updated).encode()  # commit marker always last
    entries = []
    for index, (name, content) in enumerate(changes.items()):
        target = safe(root, name)
        old = target.read_bytes() if target.exists() else None
        before_path = f'history/snapshots/{decision_id}/{name}'
        after_path = f'history/staging/{decision_id}/{index}'
        if old is not None:
            atomic(safe(root, before_path), old)
        if content is not None:
            atomic(safe(root, after_path), content)
        entries.append({'path': name, 'before': before_path if old is not None else None,
                        'before_digest': digest(old) if old is not None else None,
                        'after': after_path if content is not None else None, 'after_digest': digest(content) if content is not None else None})
    pending = {'operation': decision_id, 'expected_revision': expected_revision, 'entries': entries}
    atomic(safe(root, PENDING), encoded(pending))
    if fault:
        fault('pending')
    for entry in entries:
        if entry['after'] is None:
            safe(root, entry['path']).unlink(missing_ok=True)
        else:
            atomic(safe(root, entry['path']), safe(root, entry['after']).read_bytes())
        if fault and entry['path'] != PROJECT:
            fault('replace')
    if fault:
        fault('commit')
    safe(root, PENDING).unlink()
    return updated


def recover(root):
    root = Path(root).absolute()
    with project_lock(root):
        journal = safe(root, PENDING)
        if not journal.exists():
            return 'clean'
        pending = load(journal)
        identifier(pending['operation'])
        observed = {}
        for item in pending['entries']:
            p = safe(root, item['path'])
            actual = digest(p.read_bytes()) if p.exists() else None
            if actual not in {item['before_digest'], item['after_digest']}:
                raise ValueError('outside modification: recovery refused')
            observed[item['path']] = actual
            for kind in ('before', 'after'):
                if item[kind] is not None and digest(safe(root, item[kind]).read_bytes()) != item[kind + '_digest']:
                    raise ValueError('recovery snapshot corrupted')
        m = read_project(root, allow_pending=True, allow_legacy=True)
        committed = (m.get('last_completed_operation_id') == pending['operation'] and
                     all(observed[e['path']] == e['after_digest'] for e in pending['entries']))
        if not committed:
            for item in reversed(pending['entries']):
                target = safe(root, item['path'])
                if item['before'] is None:
                    target.unlink(missing_ok=True)
                else:
                    atomic(target, safe(root, item['before']).read_bytes())
            atomic(safe(root, f"history/staging/{pending['operation']}/aborted.json"), encoded({'status': 'aborted'}))
        journal.unlink()
        return 'completed' if committed else 'rolled_back'


def add_case(root, case_id, title, *, open_blockers=(), next_action='Research segment, journey and pain.'):
    identifier(case_id)
    m = read_project(root)
    if case_id in m['cases']:
        if m['cases'][case_id]['title'] != title:
            raise ValueError('case identity already registered; use an explicit rename')
        return resolve(root, case_id)
    updated = copy.deepcopy(m)
    relative = f'cases/{case_id}'
    if any(p.is_file() or p.is_symlink() for p in safe(root, relative).rglob('*')):
        raise ValueError('case directory contains unregistered files')
    updated['cases'][case_id] = {'title': title, 'path': relative, 'retired': False}
    if not isinstance(open_blockers, (list, tuple)) or not all(isinstance(item, str) and item.strip() for item in open_blockers):
        raise ValueError('case blockers must be non-empty strings')
    if not isinstance(next_action, str) or not next_action.strip():
        raise ValueError('case next action required')
    research = {'schema_version': '1.0', 'manifest_revision': 1, 'case_id': case_id,
                'assessment_revision': 1, 'source_bindings': [], 'topic': title, 'topic_slug': case_id,
                'created_at': now(), 'updated_at': now(), 'current_stage': 'intake', 'stages': {},
                'events': [], 'open_blockers': list(open_blockers), 'artifacts': [], 'next_action': next_action,
                'insights': {'contract_version': 1, 'path': 'case_insights.md', 'state': 'draft'}}
    publish(root, {f'{relative}/case_insights.md': initial_insights(title),
                   f'{relative}/{REGISTER}': encoded(empty_register(case_id)),
                   f'{relative}/market_research/manifest.json': encoded(research)},
            expected_revision=m['manifest_revision'], decision_id='register-' + case_id,
            reason='Register investigated case: ' + title, affected=[case_id], project=updated)
    return Path(root) / relative


def rename_case(root, case_id, title, decision_id, reason):
    root = Path(root).absolute()
    with project_lock(root):
        m = read_project(root)
        scope = resolve(root, case_id)
        if not isinstance(title, str) or not title.strip() or '\n' in title:
            raise ValueError('a single-line display title is required')
        previous = m['cases'][case_id]['title']
        m['cases'][case_id]['title'] = title
        cm = case_manifest(root, case_id)
        cm.update(topic=title, manifest_revision=cm['manifest_revision'] + 1, updated_at=now())
        if cm.get('insights', {}).get('state') == 'current':
            cm['insights']['state'] = 'update_pending'
        outputs = {f'cases/{case_id}/market_research/manifest.json': encoded(cm)}
        for filename in ('case_insights.md', 'README.md', 'feasibility.md', 'business-case.md'):
            path = scope / filename
            if path.exists():
                first, separator, rest = path.read_text().partition('\n')
                rewritten = first.replace(previous, title) + separator + rest
                outputs[f'cases/{case_id}/{filename}'] = pending_insights(rewritten) if filename == 'case_insights.md' and cm.get('insights', {}).get('state') == 'update_pending' else rewritten
        return publish_locked(root, outputs, expected_revision=m['manifest_revision'], decision_id=decision_id,
                              reason=reason, affected=[case_id], project=m)


def migrate(root, mapping, decision_id, reason, *, fault=None):
    """Explicit reversible layout switch. Existing evidence stays at original paths."""
    root = Path(root).absolute()
    with project_lock(root):
        m = read_project(root, allow_legacy=True)
        if m.get('layout_version') == VERSION:
            raise ValueError('project already uses case layout')
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError('explicit nonempty case mapping required')
        updated = copy.deepcopy(m)
        updated.update(layout_version=VERSION, title=m.get('title', m['slug']), cases={}, selection=None, selection_generation=0)
        outputs = {}
        for cid, item in mapping.items():
            identifier(cid)
            if not isinstance(item, dict) or not isinstance(item.get('title'), str) or not item['title'].strip():
                raise ValueError('mapped case title required')
            relative = f'cases/{cid}'
            if any(p.is_file() or p.is_symlink() for p in safe(root, relative).rglob('*')):
                raise ValueError('migration would overwrite existing case directory')
            bindings = [source_binding(root, b['path'], locator=b['locator'], applicability=b['applicability']) for b in item.get('sources', [])]
            updated['cases'][cid] = {'title': item['title'], 'path': relative, 'retired': False}
            cm = {'schema_version': '1.0', 'manifest_revision': 1, 'case_id': cid, 'assessment_revision': 1,
                  'source_bindings': bindings, 'topic': item['title'], 'topic_slug': cid, 'created_at': now(),
                  'updated_at': now(), 'current_stage': 'intake', 'stages': {}, 'events': [], 'artifacts': [],
                  'open_blockers': ['Legacy findings require case-specific review; no inherited passes.'],
                  'next_action': 'Review source applicability and write local segment, journey and pain assessments.'}
            cm['insights'] = {'contract_version': 1, 'path': 'case_insights.md', 'state': 'draft'}
            outputs[relative + '/market_research/manifest.json'] = encoded(cm)
            outputs[relative + '/case_insights.md'] = initial_insights(item['title'])
        return publish_locked(root, outputs, expected_revision=m['manifest_revision'], project=updated,
            decision_id=decision_id, reason=reason, affected=list(mapping), fault=fault, allow_legacy=True)


def select(root, case_id, configuration, decision_id, reason, gate_round=None):
    m = read_project(root)
    if m.get('last_selection_decision_id') == decision_id:
        if (not case_id and m['selection'] is None) or (m['selection'] and m['selection']['case_id'] == case_id and m['selection']['configuration'] == configuration):
            return m
        raise ValueError('selection decision conflict')
    if case_id:
        resolve(root, case_id)
        if not configuration.strip():
            raise ValueError('execution configuration required')
    used = dict(m.get('used_gate_rounds', {}))
    if case_id and gate_round:
        if used.get(case_id) == gate_round:
            raise ValueError(f'gate round {gate_round} already supported a selection of {case_id}')
        used[case_id] = gate_round
    updated = copy.deepcopy(m)
    if used:
        updated['used_gate_rounds'] = used
    updated['selection_generation'] += 1
    updated['last_selection_decision_id'] = decision_id
    updated['selection'] = {'case_id': case_id, 'configuration': configuration,
                            'decision_id': decision_id} if case_id else None
    outputs = mark_plan_review(root, 'Execution selection changed.')
    return publish(root, outputs, expected_revision=m['manifest_revision'], decision_id=decision_id,
            reason=reason, affected=[case_id] if case_id else [], project=updated)


def source_binding(root, relative, *, locator, applicability):
    p = safe(root, relative)
    if not p.is_file() or not p.stat().st_size or not locator.strip() or not applicability.strip():
        raise ValueError('nonempty source, locator and applicability required')
    return {'path': relative, 'digest': digest(p.read_bytes()), 'locator': locator, 'applicability': applicability}


def sources_current(root, manifest):
    bindings = list(manifest.get('source_bindings', []))
    for stage in manifest.get('stages', {}).values():
        if stage.get('status') == 'passed' and stage.get('reviewed_revision') == manifest.get('assessment_revision'):
            bindings.extend(stage.get('source_bindings', []))
    for section in manifest.get('business_plan_sections', {}).values():
        bindings.extend(section.get('source_bindings', []))
    bindings.extend(insights_bindings(root, manifest))
    for b in bindings:
        p = safe(root, b['path'])
        if not p.is_file() or digest(p.read_bytes()) != b['digest']:
            raise ValueError('stale source binding: ' + b['path'])


def insights_bindings(root, manifest):
    state = manifest.get('insights') or {}
    review_path = state.get('review_path')
    if not review_path:
        return []
    path = safe(root, review_path)
    if not path.is_file() or digest(path.read_bytes()) != state.get('review_digest'):
        raise ValueError('current insights review binding is stale')
    packet = load(path)
    return packet.get('source_bindings', [])


def require_claim_challenge(root, case_id, bindings=()):
    """Final publications share one digest-bound claim-challenge check (scripts/claim_challenge.py)."""
    try:
        from scripts.claim_challenge import bound_ledgers, require_current
    except ModuleNotFoundError:
        from claim_challenge import bound_ledgers, require_current
    ledgers = bound_ledgers(bindings)
    if not ledgers:
        try:
            ledgers = bound_ledgers(insights_bindings(root, case_manifest(root, case_id)))
        except (ValueError, OSError, KeyError):
            ledgers = []
    try:
        return require_current(root, case_id, ledgers)
    except ValueError as exc:
        raise ValueError(f'final publication refused: {exc}') from exc


def binding(root, case_id):
    m = read_project(root)
    selection = m.get('selection')
    if not selection or selection['case_id'] != case_id:
        raise ValueError('case is not selected for execution')
    case = case_manifest(root, case_id)
    sources_current(root, case)
    result = {'case_id': case_id, 'configuration': selection['configuration'],
              'selection_generation': m['selection_generation'], 'assessment_revision': case['assessment_revision']}
    econ = resolve(root, case_id) / 'economics.json'
    if econ.exists():
        try:
            from scripts.case_economics import validate
        except ModuleNotFoundError:
            from case_economics import validate
        record = load(econ)
        validate(record)
        result['economics_input_digest'] = record['input_digest']
    return result


def check_binding(root, candidate):
    if candidate != binding(root, candidate.get('case_id', '')):
        raise ValueError('stale selection/assessment binding')


def check_plan(root, plan):
    """Check a selected-case plan before every downstream consumer."""
    if plan.get('review_required'):
        raise ValueError('business plan review required: ' + plan['review_required'])
    check_binding(root, plan.get('execution_binding', {}))
    sources_current(root, plan)
    if plan.get('case_plan_binding'):
        b = plan['case_plan_binding']
        if b != source_binding(root, b['path'], locator=b['locator'], applicability=b['applicability']):
            raise ValueError('selected case plan binding changed')
        from scripts.case_business_plan import current as current_case_plan
        current_case_plan(root, plan['execution_binding']['case_id'], require_final=plan.get('publication_status') == 'final')
    try:
        from scripts.validate_case_insights import current_status
    except ModuleNotFoundError:
        from validate_case_insights import current_status
    case_id = plan.get('execution_binding', {}).get('case_id')
    insight_state = case_manifest(root, case_id).get('insights', {}).get('state') if case_id else None
    if case_id and (plan.get('publication_contract_version') == 2 or insight_state not in {None, 'draft'}) and current_status(root, case_id).get('status') != 'current':
        raise ValueError('business plan review required: selected-case insights are missing or stale')
    if case_id and case_manifest(root, case_id).get('appraisal_contract_version') == 2:
        appraisal = appraisal_status(root, case_id)
        if appraisal['status'] != 'current':
            raise ValueError('business plan review required: ' + appraisal['reason'])
    try:
        from scripts.route_workflow import missing_strategy_stages
    except ModuleNotFoundError:
        from route_workflow import missing_strategy_stages
    catalog = load(Path(__file__).resolve().parents[1] / 'config/skill-catalog.json')
    required = catalog['skills']['startup-business-builder']['strategy_stage_prerequisites']
    scope = resolve(root, plan['execution_binding']['case_id'])
    missing = missing_strategy_stages(scope / 'market_research/manifest.json', required)
    cm = case_manifest(root, plan['execution_binding']['case_id'])
    allowed = set()
    for event in cm.get('events', []):
        if (event.get('event') == 'routing_gate_override:startup-business-builder'
                and event.get('assessment_revision') == cm['assessment_revision']
                and event.get('selection_generation') == plan['execution_binding']['selection_generation']):
            allowed.update(event.get('stages', []))
    missing = [stage for stage in missing if stage not in allowed]
    if missing:
            raise ValueError('business plan prerequisites not current: ' + ', '.join(missing))
    saved = safe(root, 'strategy/strategy-plan.json')
    if (plan.get('publication_contract_version') == 2 and saved.is_file()
            and plan == load(saved)):
        if plan.get('publication_status') != 'final':
            raise ValueError('business plan review required: current plan is a progress publication')
        rendered = safe(root, 'strategy/business-plan.md')
        if not rendered.is_file():
            raise ValueError('business plan review required: rendered plan is missing')
        try:
            from scripts.publication_claims import bundle_digest, check_separate_review
        except ModuleNotFoundError:
            from publication_claims import bundle_digest, check_separate_review
        bound = list(plan.get('source_bindings', []))
        for section in plan.get('business_plan_sections', {}).values():
            for item in section.get('source_bindings', []):
                if item not in bound:
                    bound.append(item)
        review_hash = bundle_digest({'strategy/business-plan.md': rendered.read_text()}, bound)
        check_separate_review(root, plan['execution_binding']['case_id'], plan.get('independent_review'),
                              review_hash, bound,
                              f"strategy/reviews/{plan['execution_binding']['case_id']}/")


def publish_assessment(root, case_id, packet, decision_id, reason):
    root = Path(root).absolute()
    with project_lock(root):
        return _publish_assessment(root, case_id, packet, decision_id, reason)


def appraisal_status(root, case_id):
    """Check an existing final v2 appraisal's exact output and review inputs."""
    cm = case_manifest(root, case_id)
    if cm.get('appraisal_contract_version') != 2:
        return {'status': 'legacy', 'reason': 'legacy appraisal has no v2 review bundle'}
    if cm.get('appraisal_publication_status') != 'final':
        return {'status': 'progress', 'reason': 'case appraisal remains a progress publication'}
    try:
        from scripts.publication_claims import bundle_digest, check_separate_review
    except ModuleNotFoundError:
        from publication_claims import bundle_digest, check_separate_review
    try:
        contents = {}
        for binding in cm['source_bindings']:
            if binding != source_binding(root, binding['path'], locator=binding['locator'],
                                         applicability=binding['applicability']):
                raise ValueError('appraisal source changed after review')
        for rel in cm['appraisal_reviewed_outputs']:
            contents[rel] = (encoded(cm['comparison']) if rel == f'cases/{case_id}/comparison.json'
                             else safe(root, rel).read_text())
        review_hash = bundle_digest(contents, cm['source_bindings'])
        check_separate_review(root, case_id, cm['appraisal_review'], review_hash, cm['source_bindings'],
                              f'cases/{case_id}/market_research/appraisal/reviews/')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {'status': 'update_pending', 'reason': str(exc)}
    return {'status': 'current', 'bundle_digest': review_hash}


def prepare_assessment(root, case_id, packet):
    """Render the exact reviewable appraisal bundle without publishing it."""
    root = Path(root).absolute()
    with project_lock(root):
        return _publish_assessment(root, case_id, packet, 'preview', 'Prepare appraisal review', preview=True)


def record_question(root, case_id, question, decision_id, reason):
    """Persist a founder's research question in existing coaching state."""
    root = Path(root).absolute()
    with project_lock(root):
        project = read_project(root)
        cm = case_manifest(root, case_id)
        if not isinstance(question, dict) or set(question) - {'id', 'question', 'status', 'answer_binding'}:
            raise ValueError('question needs id, text, status and optional answer binding')
        qid = question.get('id')
        if not isinstance(qid, str) or not re.fullmatch(r'[a-z][a-z0-9-]*', qid):
            raise ValueError('invalid research question identifier')
        if not isinstance(question.get('question'), str) or not question['question'].strip() or question.get('status') not in {'open', 'partial', 'answered'}:
            raise ValueError('research question needs text and valid status')
        binding = question.get('answer_binding')
        if question['status'] in {'answered', 'partial'}:
            if not isinstance(binding, dict) or binding != source_binding(root, binding['path'], locator=binding['locator'], applicability=binding['applicability']):
                raise ValueError('answered research question needs a current source binding')
            if not binding['path'].startswith((f'cases/{case_id}/', 'market_research/')):
                raise ValueError('answer source must be case-local or shared research')
            if not binding['path'].startswith(f'cases/{case_id}/') and not re.search(r'\bcase(?:[_ -]?id)?[:= -]+' + re.escape(case_id) + r'\b', binding['applicability'], re.I):
                raise ValueError('shared answer needs case applicability')
        elif binding is not None:
            raise ValueError('open question cannot claim a completed answer')
        cm = copy.deepcopy(cm)
        coaching = cm.setdefault('coaching', {'known_answers': [], 'unresolved_inputs': [], 'pending_question': ''})
        questions = [q for q in coaching.get('research_questions', []) if q['id'] != qid]
        questions.append(question)
        coaching['research_questions'] = sorted(questions, key=lambda q: q['id'])
        coaching['updated_at'] = now()
        cm['manifest_revision'] += 1
        cm['updated_at'] = now()
        outputs = {}
        if cm.get('insights', {}).get('state') == 'current':
            cm['insights']['state'] = 'update_pending'
            path = resolve(root, case_id) / 'case_insights.md'
            outputs[f'cases/{case_id}/case_insights.md'] = pending_insights(path.read_text())
        outputs[f'cases/{case_id}/market_research/manifest.json'] = encoded(cm)
        return publish_locked(root, outputs, expected_revision=project['manifest_revision'],
                              decision_id=decision_id, reason=reason, affected=[case_id])


AUTHORED_ENTRY_FIELDS = {'id', 'statement', 'type', 'importance', 'status', 'evidence_refs',
                         'counter_evidence_refs', 'confidence_note'}
IMPORTANCE_RANK = {'critical': 0, 'high': 1, 'medium': 2, 'low': 3}
STATUS_RANK = {'unknown': 0, 'contested': 1, 'supported': 2, 'refuted': 3}
REFUTING_MODULE = 'opportunity-risk-designer'


def _ref_ids(data):
    """Every claim/evidence/experiment identifier a reference may name inside a bound file."""
    found = set()
    stack = [data]
    while stack:
        item = stack.pop()
        if isinstance(item, dict):
            for key in ('claim_id', 'evidence_id', 'id'):
                if isinstance(item.get(key), (str, int)):
                    found.add(str(item[key]))
            stack.extend(item.values())
        elif isinstance(item, list):
            stack.extend(item)
    return found


def check_register_ref(root, case_id, ref, pending=None):
    """Resolve a {path, digest, id} reference against current case-local or shared bytes.

    ``pending`` maps project-relative paths to bytes published in the same commit.
    """
    if not isinstance(ref, dict) or set(ref) != {'path', 'digest', 'id'}:
        raise ValueError('register reference needs exactly path, digest and id')
    path = ref['path']
    if not isinstance(path, str) or not path.startswith((f'cases/{case_id}/', 'market_research/')):
        raise ValueError('register reference must be case-local or shared research: ' + str(path))
    target = safe(root, path)
    if pending and path in pending:
        raw = pending[path]
    elif not target.is_file():
        raise ValueError('register reference is missing: ' + path)
    else:
        raw = target.read_bytes()
    if digest(raw) != ref['digest']:
        raise ValueError('register reference is stale: ' + path)
    text = raw.decode('utf-8')
    if path.endswith('.jsonl'):
        records = [json.loads(line) for line in text.splitlines() if line.strip()]
        ids = _ref_ids(records)
    else:
        data = json.loads(text)
        ids = _ref_ids(data)
        if isinstance(data, list) and isinstance(ref['id'], int) and 0 <= ref['id'] < len(data):
            ids.add(str(ref['id']))
    if str(ref['id']) not in ids:
        raise ValueError(f"register reference id {ref['id']} does not resolve in {path}")


def _check_card_refs(root, case_id, entry, owners):
    """Refuse references to cards changed after freezing, and a status that only learning tests decide.

    ``owners`` maps a responder list to its cards; the list counts like the card itself."""
    def cards(ref):
        try:
            data = load(safe(root, ref['path']))
        except ValueError:  # JSON lines
            data = None
        return owners.get(ref['path'], []) + ([data] if isinstance(data, dict) and 'library_id' in data else [])

    evidence, counter = entry['evidence_refs'], entry['counter_evidence_refs']
    for card in [card for ref in evidence + counter for card in cards(ref)]:
        if card.get('frozen_digest') and (any(key not in card for key in FROZEN_FIELDS)
                                          or card['frozen_digest'] != frozen_digest(card)):
            raise ValueError(f"{entry['id']}: experiment card {card.get('id')} changed after it was frozen and cannot be cited")

    def learning(ref):
        return any(card.get('purpose') == 'learning' for card in cards(ref))

    deciding = {'supported': [evidence], 'refuted': [counter or evidence], 'contested': [evidence, counter]}
    if any(side and all(map(learning, side)) for side in deciding.get(entry['status'], [])):
        raise ValueError(f"{entry['id']}: a learning test only finds people to interview and cannot make an assumption "
                         f"{entry['status']}; cite reviewed interviews or a decision test, with the learning test as context")


def _riskiest(entries):
    open_entries = [e for e in entries if e['status'] in {'unknown', 'contested'}]
    return [e['id'] for e in sorted(open_entries, key=lambda e: (IMPORTANCE_RANK[e['importance']],
                                                                 STATUS_RANK[e['status']], e['id']))]


def _apply_register_draft(root, case_id, current, draft, owner, *, reason, history_ref=None, pending=None):
    """Return the next register from an authored draft; raise ValueError on any rule breach.

    Shared by publish_assumptions and experiment_close. Publisher-owned fields
    (revision, timestamps, history, riskiest) are never taken from the draft.
    """
    from scripts.validate_case_artifacts import validate_register
    if not isinstance(draft, dict) or set(draft) - {'revision', 'owner_module', 'entries'}:
        raise ValueError('register draft needs revision, owner_module and entries only')
    if draft.get('revision') != current['revision']:
        raise ValueError('register revision conflict')
    if not isinstance(owner, str) or not owner.strip():
        raise ValueError('register owner_module required')
    entries = draft.get('entries')
    if not isinstance(entries, list):
        raise ValueError('register entries must be a list')
    previous = {e['id']: e for e in current['entries']}
    owners = {}
    for card in experiment_cards(root, case_id):
        if card.get('responders_ref'):
            owners.setdefault(card['responders_ref']['path'], []).append(card)
    authored_ids = []
    stamp = now()
    nxt = []
    for authored in entries:
        if not isinstance(authored, dict) or set(authored) != AUTHORED_ENTRY_FIELDS:
            raise ValueError('register entry fields must be exactly: ' + ', '.join(sorted(AUTHORED_ENTRY_FIELDS)))
        authored_ids.append(authored['id'])
        for ref in authored['evidence_refs'] + authored['counter_evidence_refs']:
            check_register_ref(root, case_id, ref, pending)
        _check_card_refs(root, case_id, authored, owners)
        old = previous.get(authored['id'])
        if authored['status'] == 'refuted' and (old is None or old['status'] != 'refuted') and owner != REFUTING_MODULE:
            raise ValueError(f'only {REFUTING_MODULE} may refute an assumption')
        if old is not None and all(old[k] == authored[k] for k in AUTHORED_ENTRY_FIELDS):
            nxt.append(old)
            continue
        history = list(old['history']) if old else []
        if old is None or old['status'] != authored['status']:
            refs = authored['evidence_refs'] + authored['counter_evidence_refs']
            history.append({'at': stamp, 'from': old['status'] if old else None, 'to': authored['status'],
                            'reason': reason,
                            'ref': history_ref or (refs[-1] if refs else None)})
        nxt.append({**authored, 'owner_module': owner, 'updated_at': stamp,
                    'revision': old['revision'] + 1 if old else 1, 'history': history})
    removed = sorted(set(previous) - set(authored_ids))
    if removed:
        raise ValueError('register entries cannot be removed (mark them refuted instead): ' + ', '.join(removed))
    register = {'schema_version': 1, 'case_id': case_id, 'revision': current['revision'] + 1,
                'updated_at': stamp, 'entries': nxt, 'riskiest': _riskiest(nxt)}
    errors = validate_register(register)
    if errors:
        raise ValueError('invalid register: ' + '; '.join(errors))
    return register


def _mark_insights_pending(root, case_id, cm, outputs):
    if cm.get('insights', {}).get('state') == 'current':
        cm['insights']['state'] = 'update_pending'
        path = resolve(root, case_id) / 'case_insights.md'
        outputs[f'cases/{case_id}/case_insights.md'] = pending_insights(path.read_text())


def publish_assumptions(root, case_id, draft, decision_id, reason):
    """Commit an authored register draft under the project lock and mark insights pending."""
    root = Path(root).absolute()
    with project_lock(root):
        project = read_project(root)
        current = assumption_register(root, case_id)
        register = _apply_register_draft(root, case_id, current, draft,
                                         draft.get('owner_module') if isinstance(draft, dict) else None, reason=reason)
        _publish_case_files(root, case_id, {f'cases/{case_id}/{REGISTER}': encoded(register)},
                            decision_id, reason, project)
        return register


EXPERIMENTS = 'experiments'
SMOKE_TEST_CARDS = ('message-smoke-test', 'priced-fake-door')
BUDGET_FILE = 'budget.approval.json'
FROZEN_FIELDS = ('hypothesis', 'kill_rule', 'sample_plan', 'variants')


def _card_path(case_id, exp_id):
    if not isinstance(exp_id, str) or not re.fullmatch(r'E-[a-z0-9][a-z0-9-]*', exp_id):
        raise ValueError('invalid experiment identifier')
    return f'cases/{case_id}/{EXPERIMENTS}/{exp_id}.json'


def frozen_digest(card):
    """Digest of the predeclared fields; ``purpose`` counts only when present, so older cards keep their digest."""
    keys = FROZEN_FIELDS + (('purpose',) if 'purpose' in card else ())
    return digest(encoded({key: card[key] for key in keys}).encode())


def experiment_card(root, case_id, exp_id):
    path = safe(Path(root).absolute(), _card_path(case_id, exp_id))
    if not path.is_file():
        raise ValueError('unknown experiment ' + exp_id)
    return json.loads(path.read_text())


def experiment_cards(root, case_id):
    folder = resolve(root, case_id) / EXPERIMENTS
    return [json.loads(path.read_text()) for path in sorted(folder.glob('E-*.json'))] if folder.is_dir() else []


def _library_entry(library_id):
    from scripts.validate_case_artifacts import load_library
    return next(item for item in load_library(ROOT)['experiments'] if item['id'] == library_id)


def _check_card(card):
    from scripts.validate_case_artifacts import load_library, validate_card
    errors = validate_card(card, load_library(ROOT))
    if errors:
        raise ValueError('invalid experiment card: ' + '; '.join(errors))


def _bind_file_ref(root, case_id, ref):
    """Re-bind a mutable side file (budget approval, responder ledger) to its current bytes."""
    if not isinstance(ref, dict) or not isinstance(ref.get('path'), str):
        raise ValueError('experiment file reference needs a path')
    if not ref['path'].startswith((f'cases/{case_id}/', 'market_research/')):
        raise ValueError('experiment file reference must be case-local or shared research: ' + ref['path'])
    target = safe(root, ref['path'])
    if not target.is_file():
        raise ValueError('experiment file reference is missing: ' + ref['path'])
    return {'path': ref['path'], 'digest': digest(target.read_bytes())}


def _check_budget_name(ref):
    path = ref.get('path') if isinstance(ref, dict) else None
    if isinstance(path, str) and Path(path).name != BUDGET_FILE:
        raise ValueError(f'not a budget approval file: {path}; a smoke test needs a file named {BUDGET_FILE} with status approved, '
                         'approved_by, approved_at and requested_amount')


def budget_approval(root, case_id, ref):
    """(re-bound reference, approval) of a smoke-test budget file that is approved; ValueError names what is wrong."""
    try:
        _check_budget_name(ref)
    except ValueError as exc:
        raise ValueError(f"{exc}; the card still points to {ref['path']}: plan a new card with `supersedes` set to this card's id "
                         '(without `supersedes` if this card is already running) and authorization_refs naming the new file') from None
    bound = _bind_file_ref(root, case_id, ref)
    try:
        approval = load(safe(root, bound['path']))
    except ValueError:
        approval = None
    if not isinstance(approval, dict) or approval.get('status') != 'approved':
        raise ValueError('authorization is not approved: ' + bound['path'])
    missing = [key for key in ('approved_by', 'approved_at') if not isinstance(approval.get(key), str) or not approval[key].strip()]
    amount = approval.get('requested_amount')
    if type(amount) not in {int, float} or not 0 <= amount < float('inf'):
        missing.append('requested_amount (a number of 0 or more)')
    if missing:
        raise ValueError(f"budget approval {bound['path']} lacks: {', '.join(missing)}")
    return bound, approval


def _approval_lines(root, case_id, card):
    """Who approved a smoke test, when, how much and what for, to read back to the founder."""
    lines = []
    for ref in card['authorization_refs'] if card['library_id'] in SMOKE_TEST_CARDS else []:
        approval = budget_approval(root, case_id, ref)[1]
        amount = f"{approval['requested_amount']} {approval.get('currency') or ''}".rstrip()
        lines.append(f"Budget approved by {approval['approved_by']} on {approval['approved_at']}: {amount}, "
                     f"for: {approval.get('decision_informed') or '(not recorded)'}")
    return lines


def response_summary(card):
    """Imported counts in the founder's words. Older imports put clicks and signups in one stage and say so."""
    stages = [stage for variant in (card.get('result') or {}).get('counts', {}).values() for stage in variant.values()]
    responded, booked = (sum(stage.get(key, 0) for stage in stages) for key in ('responded', 'booked'))
    if stages and all('clicked' in stage for stage in stages):
        clicked = sum(stage['clicked'] for stage in stages)
        return f'{clicked} clicked, {responded} signed up, {booked} booked' if clicked or responded else ''
    return f'{responded} responded (clicks and signups), {booked} booked' if responded else ''


def _publish_case_files(root, case_id, outputs, decision_id, reason, project, cm=None):
    cm = copy.deepcopy(cm or case_manifest(root, case_id))
    cm['manifest_revision'] += 1
    cm['updated_at'] = now()
    _mark_insights_pending(root, case_id, cm, outputs)
    pending = {k: (v.encode() if isinstance(v, str) else v) for k, v in outputs.items()}
    cm['decision_kpis'] = decision_kpis(root, case_id, pending=pending, manifest=cm)
    outputs[f'cases/{case_id}/market_research/manifest.json'] = encoded(cm)
    return publish_locked(root, outputs, expected_revision=project['manifest_revision'],
                          decision_id=decision_id, reason=reason, affected=[case_id])


def experiment_plan(root, case_id, draft, decision_id, reason):
    """Commit an authored card as planned and freeze its hypothesis, threshold, kill rule and sample plan."""
    root = Path(root).absolute()
    with project_lock(root):
        project = read_project(root)
        if not isinstance(draft, dict) or draft.get('status') not in {None, 'planned'} or draft.get('result') is not None:
            raise ValueError('a new experiment card has no status or result yet')
        card = {**draft, 'status': 'planned', 'result': None}
        card['frozen_digest'] = frozen_digest(card) if all(k in card for k in FROZEN_FIELDS) else None
        _check_card(card)
        for ref in card['authorization_refs'] if card['library_id'] in SMOKE_TEST_CARDS else []:
            _check_budget_name(ref)
        path = _card_path(case_id, card['id'])
        if safe(root, path).exists():
            raise ValueError('experiment already exists: ' + card['id'] + '; supersede it with a new card')
        known = {e['id'] for e in assumption_register(root, case_id)['entries']}
        missing = [a for a in card['assumption_ids'] if a not in known]
        if missing:
            raise ValueError('experiment assumptions are not in the register: ' + ', '.join(missing))
        card['authorization_refs'] = [_bind_file_ref(root, case_id, ref) for ref in card['authorization_refs']]
        if card['responders_ref']:
            card['responders_ref'] = _bind_file_ref(root, case_id, card['responders_ref'])
        outputs = {path: encoded(card)}
        if card['supersedes']:
            old = experiment_card(root, case_id, card['supersedes'])
            if old['status'] not in {'planned', 'approved'}:
                raise ValueError('only planned or approved experiments can be superseded')
            outputs[_card_path(case_id, old['id'])] = encoded({**old, 'status': 'superseded'})
        _publish_case_files(root, case_id, outputs, decision_id, reason, project)
        return card


def experiment_transition(root, case_id, exp_id, action, decision_id, reason):
    """Move a card planned→approved (authorization checked) or approved→running."""
    root = Path(root).absolute()
    with project_lock(root):
        project = read_project(root)
        card = experiment_card(root, case_id, exp_id)
        if action == 'approve':
            if card['status'] != 'planned':
                raise ValueError('only a planned experiment can be approved')
            if _library_entry(card['library_id'])['authorization_needed'] != 'none':
                if not card['authorization_refs']:
                    raise ValueError('this experiment type needs an authorization reference before approval')
                bound = []
                for ref in card['authorization_refs']:
                    if card['library_id'] in SMOKE_TEST_CARDS:
                        bound.append(budget_approval(root, case_id, ref)[0])
                        continue
                    ref = _bind_file_ref(root, case_id, ref)
                    if json.loads(safe(root, ref['path']).read_text()).get('status') != 'approved':
                        raise ValueError('authorization is not approved: ' + ref['path'])
                    bound.append(ref)
                card = {**card, 'authorization_refs': bound}
            nxt = 'approved'
        elif action == 'start':
            if card['status'] != 'approved':
                raise ValueError('only an approved experiment can start')
            nxt = 'running'
        else:
            raise ValueError('experiment action must be approve or start')
        card = {**card, 'status': nxt}
        _publish_case_files(root, case_id, {_card_path(case_id, exp_id): encoded(card)}, decision_id, reason, project)
        return card


def _metric_total(card, counts):
    metric = card['hypothesis']['threshold']['metric']
    return sum(stage[metric] for variant in counts.values() for stage in variant.values())


def _meets_threshold(card, counts):
    """Pass needs the absolute count and the predeclared rate (value per sample) over qualified visitors."""
    threshold = card['hypothesis']['threshold']
    total = _metric_total(card, counts)
    eligible = sum(stage['eligible'] for variant in counts.values() for stage in variant.values())
    if total < threshold['value'] or eligible == 0:
        return False
    return total * threshold['sample'] >= threshold['value'] * eligible


def experiment_close(root, case_id, exp_id, result, decision_id, reason):
    """Close an experiment against its predeclared rule and apply its assumption updates atomically."""
    root = Path(root).absolute()
    with project_lock(root):
        project = read_project(root)
        card = experiment_card(root, case_id, exp_id)
        if card['status'] not in {'approved', 'running'}:
            raise ValueError('only approved or running experiments can be closed')
        if card['frozen_digest'] != frozen_digest(card):
            raise ValueError('frozen experiment fields changed after planning')
        closed = {**card, 'status': 'closed', 'result': result}
        _check_card(closed)
        if result['interpretation'] is None:
            raise ValueError('closing an experiment needs an interpretation')
        if card.get('purpose') == 'learning' and (result['interpretation'] == 'pass' or result['assumption_updates']):
            raise ValueError('a learning test finds people to interview and changes no assumption: close it as pivot, repeat or '
                             'stop with empty assumption_updates; the reviewed interviews decide the assumption')
        if result['interpretation'] == 'pass' and not _meets_threshold(card, result['counts']):
            raise ValueError('pass below predeclared threshold')
        card_path = _card_path(case_id, exp_id)
        card_bytes = encoded(closed).encode()
        ref = {'path': card_path, 'digest': digest(card_bytes), 'id': exp_id}
        current = assumption_register(root, case_id)
        entries = [{k: e[k] for k in AUTHORED_ENTRY_FIELDS} for e in current['entries']]
        by_id = {e['id']: e for e in entries}
        for update in result['assumption_updates']:
            entry = by_id.get(update['assumption_id'])
            if entry is None or update['assumption_id'] not in card['assumption_ids']:
                raise ValueError('assumption not tested by this experiment: ' + update['assumption_id'])
            entry['status'] = update['to']
            if update['to'] == 'supported':
                entry['evidence_refs'] = entry['evidence_refs'] + [ref]
            elif update['to'] in {'refuted', 'contested'}:
                entry['counter_evidence_refs'] = entry['counter_evidence_refs'] + [ref]
            entry['confidence_note'] = update['reason']
        register = _apply_register_draft(root, case_id, current,
                                         {'revision': current['revision'], 'owner_module': REFUTING_MODULE, 'entries': entries},
                                         REFUTING_MODULE, reason=reason, history_ref=ref, pending={card_path: card_bytes})
        outputs = {card_path: card_bytes, f'cases/{case_id}/{REGISTER}': encoded(register)}
        _publish_case_files(root, case_id, outputs, decision_id, reason, project)
        return closed


def decision_kpis(root, case_id, *, pending=None, manifest=None):
    """Publisher-computed decision progress; ``pending`` maps paths to bytes in the same commit."""
    root = Path(root).absolute()
    pending = pending or {}
    reg_path = f'cases/{case_id}/{REGISTER}'
    if reg_path in pending:
        register = json.loads(pending[reg_path])
    elif (resolve(root, case_id) / REGISTER).is_file():
        register = assumption_register(root, case_id)
    else:
        register = {'entries': []}
    cards = {c['id']: c for c in experiment_cards(root, case_id)}
    for path, data in pending.items():
        if path.startswith(f'cases/{case_id}/{EXPERIMENTS}/') and data is not None:
            card = json.loads(data)
            cards[card['id']] = card
    active = [c for c in cards.values() if c.get('status') != 'superseded']
    critical = [e for e in register['entries'] if e['importance'] == 'critical']
    stamps = [h['at'] for e in register['entries'] for h in e.get('history', [])]
    cm = manifest or case_manifest(root, case_id)
    created = cm.get('created_at') or now()
    try:
        days = max(0, int((time.time() - calendar.timegm(time.strptime(created[:19], '%Y-%m-%dT%H:%M:%S'))) // 86400))
    except ValueError:
        days = None
    return {'days_since_registration': days, 'critical_assumptions': len(critical),
            'critical_tested': sum(1 for e in critical if e['status'] != 'unknown'),
            'experiments_planned': len(active), 'experiments_closed': sum(1 for c in active if c.get('status') == 'closed'),
            'last_material_change_at': max(stamps) if stamps else None}


def register_research_assignment(root, case_id, assignment, decision_id, reason):
    """Freeze the requested case scope in the existing case manifest."""
    root = Path(root).absolute()
    with project_lock(root):
        project = read_project(root)
        cm = case_manifest(root, case_id)
        required = {'schema_version', 'decision', 'customer_segment', 'locales',
                    'parent_run', 'capture_runs', 'source_plan_path'}
        version = assignment.get('schema_version') if isinstance(assignment, dict) else None
        v2_extra = {'studies', 'capture_owners', 'coverage_cells', 'overlap_reviews'}
        if (not isinstance(assignment, dict) or version not in {1, 2}
                or set(assignment) != (required if version == 1 else required | v2_extra)):
            raise ValueError('research assignment has invalid fields or version')
        if any(not isinstance(assignment.get(key), str) or len(assignment[key].strip()) < minimum
               for key, minimum in (('decision', 12), ('customer_segment', 3))):
            raise ValueError('research assignment needs a decision and customer segment')
        locales = assignment['locales']
        if (not isinstance(locales, list) or not locales or len(locales) != len(set(locales))
                or any(not isinstance(item, str) or not re.fullmatch(r'[A-Z]{2}:[a-z]{2}(?:-[a-z]{4})?', item) for item in locales)):
            raise ValueError('research assignment needs unique COUNTRY:language locales')
        parent = assignment['parent_run']
        captures = assignment['capture_runs']
        prefix = f'cases/{case_id}/market_research/pain_points/runs/'
        if (not isinstance(parent, str) or not parent.startswith(prefix)
                or not isinstance(captures, list) or len(captures) != len(set(captures))
                or any(not isinstance(item, str) or not item.startswith(prefix)
                       or (version == 1 and item == parent) for item in captures)
                or assignment['source_plan_path'] != parent + '/customer-feedback/customer-feedback-source-plan.json'):
            raise ValueError('research assignment runs and source plan must be case-local')
        for rel in [parent, *captures]:
            path = safe(root, rel)
            if not path.is_dir() or path.is_symlink():
                raise ValueError(f'research assignment run is missing: {rel}')
        if not safe(root, assignment['source_plan_path']).is_file():
            raise ValueError('research assignment source plan is missing')
        if version == 2:
            studies = assignment['studies']
            owners = assignment['capture_owners']
            cells = assignment['coverage_cells']
            overlap_reviews = assignment['overlap_reviews']
            if (not isinstance(studies, list) or not studies or not isinstance(owners, list)
                    or not isinstance(cells, list) or not cells or not isinstance(overlap_reviews, list)):
                raise ValueError('v2 assignment needs studies, capture owners and coverage cells')
            seen_studies = set()
            for study in studies:
                if not isinstance(study, dict) or set(study) != {'run_dir', 'source_plan_path', 'source_plan_sha256', 'relation', 'applicability'}:
                    raise ValueError('v2 study binding is malformed')
                rel = study['run_dir']
                path = study['source_plan_path']
                if (rel in seen_studies or not isinstance(rel, str) or not rel.startswith(prefix)
                        or path != rel + '/customer-feedback/customer-feedback-source-plan.json'
                        or study['relation'] not in {'target', 'adjacent', 'context'}
                        or not isinstance(study['applicability'], str) or len(study['applicability'].strip()) < 20
                        or not safe(root, rel).is_dir() or safe(root, path).is_symlink()
                        or not safe(root, path).is_file() or digest(safe(root, path).read_bytes()) != study['source_plan_sha256']):
                    raise ValueError('v2 study is missing, changed or outside the case')
                seen_studies.add(rel)
            if parent not in seen_studies:
                raise ValueError('v2 assignment must include its delivery anchor study')
            owned = {}
            for owner in owners:
                if (not isinstance(owner, dict) or set(owner) != {'capture_run', 'study_run'}
                        or owner['capture_run'] in owned or owner['study_run'] not in seen_studies):
                    raise ValueError('v2 capture owner is invalid or duplicated')
                owned[owner['capture_run']] = owner['study_run']
            if set(owned) != set(captures):
                raise ValueError('v2 capture owners must cover every declared capture exactly once')
            for cell in cells:
                if (not isinstance(cell, dict) or set(cell) != {'question', 'locale', 'frame', 'study_run', 'cell_id'}
                        or cell['locale'] not in locales or cell['frame'] not in {'topic_led_voc', 'entity_led_feedback'}
                        or cell['study_run'] not in seen_studies or not isinstance(cell['question'], str)
                        or len(cell['question'].strip()) < 12):
                    raise ValueError('v2 assignment coverage cell is malformed')
        cm = copy.deepcopy(cm)
        cm['research_assignment'] = assignment
        cm['manifest_revision'] += 1
        cm['updated_at'] = now()
        cm.setdefault('events', []).append({'ts': now(), 'event': 'research_assignment', 'decision_id': decision_id})
        return publish_locked(root, {f'cases/{case_id}/market_research/manifest.json': encoded(cm)},
                              expected_revision=project['manifest_revision'], decision_id=decision_id,
                              reason=reason, affected=[case_id])


def check_legacy_insights_conversion(root, case_id, manifest):
    """Do not delete a legacy narrative while current consumers still use it."""
    legacy_rel = f'cases/{case_id}/README.md'
    if not safe(root, legacy_rel).is_file():
        return
    consumers = []

    def check(bindings, owner):
        if any(binding.get('path') == legacy_rel for binding in bindings):
            consumers.append(owner)

    for owner_id, entry in read_project(root)['cases'].items():
        if entry.get('retired') and owner_id != case_id:
            continue
        cm = manifest if owner_id == case_id else case_manifest(root, owner_id)
        check(cm.get('source_bindings', []), f'case {owner_id} source_bindings')
        for stage_name, stage in cm.get('stages', {}).items():
            owner = f'case {owner_id} stage {stage_name}'
            check(stage.get('source_bindings', []), owner)
            if owner_id == case_id and any(
                    (item.get('path') if isinstance(item, dict) else item) == 'README.md'
                    for item in stage.get('artifacts', [])):
                consumers.append(owner + ' artifacts')
        for question in cm.get('coaching', {}).get('research_questions', []):
            check([question.get('answer_binding') or {}], f'case {owner_id} question {question["id"]}')
        check(insights_bindings(root, cm), f'case {owner_id} insights')
    plan_path = safe(root, 'strategy/strategy-plan.json')
    if plan_path.is_file():
        plan = load(plan_path)
        check(plan.get('source_bindings', []), 'selected plan source_bindings')
        for section, item in plan.get('business_plan_sections', {}).items():
            check(item.get('source_bindings', []), f'selected plan section {section}')
    if consumers:
        raise ValueError('legacy README still has current consumers; refresh their original-source references before conversion: '
                         + '; '.join(sorted(set(consumers))))


def publish_insights(root, case_id, packet, decision_id, reason):
    """Publish one reviewed synthesis using the existing case transaction."""
    root = Path(root).absolute()
    with project_lock(root):
        try:
            from scripts import validate_case_insights as insights
            from scripts.verify_numeric_claims import checked_claims
        except ModuleNotFoundError:
            import validate_case_insights as insights
            from verify_numeric_claims import checked_claims
        project = read_project(root)
        cm = case_manifest(root, case_id)
        text, _, _ = insights.validate_packet(root, case_id, packet, manifest=cm)
        if (packet.get('publication_contract_version') or 1) >= 2 and packet.get('scope_status', 'complete') == 'complete':
            require_claim_challenge(root, case_id, packet.get('source_bindings', []))
        scope = resolve(root, case_id)
        review_path = f'cases/{case_id}/market_research/case_insights/reviews/{decision_id}.json'
        if safe(root, review_path).exists():
            raise ValueError('insights review identifier already published')
        review_bytes = encoded(packet).encode()
        claims = packet.get('numeric_claims', [])
        _, numeric = checked_claims(root, {'case_insights.md': packet['document']}, claims, packet['source_bindings'])
        prior_path = scope / 'numeric-claims.json'
        retained = []
        if prior_path.is_file():
            for claim in load(prior_path).get('claims', []):
                if claim.get('document') in {'README.md', 'case_insights.md'}:
                    continue
                authored = {k: v for k, v in claim.items() if k not in {'check_status', 'source_sha256'}}
                marker = '{{source_numeric.' + authored['id'] + '}}'
                binding = [authored['source_binding']] if authored['status'] == 'verified' else []
                checked_claims(root, {authored['document']: marker}, [authored], binding)
                retained.append(claim)
        all_claims = retained + numeric['claims']
        if len({row['id'] for row in all_claims}) != len(all_claims):
            raise ValueError('numeric claim identifier collides with retained annex claim')
        receipt = {'schema_version': '1.0', 'claims': all_claims,
                   'verified_count': sum(c['check_status'] == 'verified' for c in all_claims),
                   'unverified_count': sum(c['check_status'] == 'unverified' for c in all_claims)}
        cm = copy.deepcopy(cm)
        cm['manifest_revision'] += 1
        cm['updated_at'] = now()
        if packet.get('comparison') and not cm.get('comparison'):
            cm['comparison'] = {**packet['comparison'], 'assessment_revision': cm['assessment_revision']}
        legacy_rel = f'cases/{case_id}/README.md'
        legacy = scope / 'README.md'
        if legacy.is_file() and any(b['path'] == legacy_rel for b in packet['source_bindings']):
            raise ValueError('old README cannot remain a current insights source after conversion')
        if legacy.is_file():
            # Consumer checks ran during validation. Retire only the obsolete
            # output registration; evidence bindings and stage passes stay intact.
            cm['artifacts'] = [path for path in cm.get('artifacts', []) if path != 'README.md']
            cm.get('document_bindings', {}).pop('README.md', None)
        post_rows = insights.inventory(root, case_id, manifest=cm,
                                       source_bindings=packet['source_bindings'], include_previous=False)
        if legacy.is_file():
            post_rows = [row for row in post_rows if row['path'] != legacy_rel]
        post_hash = insights.inventory_digest(root, case_id, manifest=cm, rows=post_rows)
        cm['insights'] = {'contract_version': packet.get('publication_contract_version', 1), 'path': 'case_insights.md', 'state': 'current',
                          'document_digest': digest(text.encode()), 'inventory_digest': post_hash,
                          'review_path': review_path, 'review_digest': digest(review_bytes),
                          'assessment_revision': cm['assessment_revision'], 'published_at': now(),
                          'scope_status': packet.get('scope_status', 'complete'),
                          'pending_summary': packet.get('pending_summary')}
        cm.setdefault('events', []).append({'ts': now(), 'event': 'case_insights', 'decision_id': decision_id})
        cm['decision_kpis'] = decision_kpis(root, case_id, manifest=cm)
        outputs = {f'cases/{case_id}/case_insights.md': text,
                   review_path: review_bytes,
                   f'cases/{case_id}/numeric-claims.json': encoded(receipt),
                   f'cases/{case_id}/market_research/manifest.json': encoded(cm)}
        if legacy.is_file():
            outputs[legacy_rel] = None
        return publish_locked(root, outputs, expected_revision=project['manifest_revision'],
                              decision_id=decision_id, reason=reason, affected=[case_id])


def _publish_assessment(root, case_id, packet, decision_id, reason, *, preview=False):
    """Final publisher for opportunity-risk-designer's bounded appraisal mode."""
    scope = resolve(root, case_id)
    m = read_project(root)
    cm = case_manifest(root, case_id)
    if set(packet) - {'assessment_revision', 'manifest_revision', 'documents', 'source_bindings', 'economics_inputs', 'material_change', 'economics_input_digest', 'comparison', 'numeric_claims', 'publication_contract_version', 'publication_claims', 'business_plan_sections', 'publication_status', 'independent_review'}:
        raise ValueError('unknown appraisal fields; author inputs, never calculated results')
    if packet.get('manifest_revision') != cm['manifest_revision']:
        raise ValueError('case publication revision conflict')
    if packet.get('assessment_revision') != cm['assessment_revision']:
        raise ValueError('assessment revision conflict')
    try:
        from scripts.evidence_scout.validate_research_completion import initial_case_evidence
    except ModuleNotFoundError:
        from evidence_scout.validate_research_completion import initial_case_evidence
    evidence = initial_case_evidence(root, case_id, packet.get('source_bindings', []))
    if evidence['status'] != 'eligible':
        raise ValueError('reviewed initial case evidence required: ' + ', '.join(evidence['missing']))
    docs = packet.get('documents', {})
    allowed_docs = {'feasibility.md', 'business-case.md'} | ({'README.md'} if not cm.get('insights') else set())
    if not docs or any(name not in allowed_docs for name in docs):
        raise ValueError('appraisal may only publish designated case narratives')
    if any(not isinstance(body, str) or not body.strip() for body in docs.values()):
        raise ValueError('empty assessment document')
    version = packet.get('publication_contract_version', 1)
    if version not in {1, 2}:
        raise ValueError('unsupported appraisal publication contract')
    if version == 2:
        sections = packet.get('business_plan_sections')
        if not isinstance(sections, dict) or set(sections) != set(PLAN_SECTIONS):
            raise ValueError('v2 appraisal needs every business plan decision section')
        lines = ['# Conditional business case', '']
        for key in PLAN_SECTIONS:
            row = sections[key]
            if (not isinstance(row, dict) or row.get('status') not in {'supported', 'provisional', 'missing', 'not_applicable'}
                    or not isinstance(row.get('text'), str) or len(row['text'].strip()) < 25):
                raise ValueError('decision-useful section status and explanation required: ' + key)
            if row['status'] in {'missing', 'not_applicable'} and not row.get('next_action'):
                raise ValueError('missing or inapplicable section needs decision consequence and next action: ' + key)
            lines += ['## ' + key.replace('_', ' ').title(), '', 'Status: ' + row['status'], '', row['text'], '']
            if row.get('next_action'):
                lines += ['Decision consequence and next action: ' + row['next_action'], '']
        docs = {**docs, 'business-case.md': '\n'.join(lines)}
    bindings = packet.get('source_bindings')
    if not isinstance(bindings, list) or not bindings:
        raise ValueError('explicit source-use bindings required')
    for b in bindings:
        if b.get('path') in {f'cases/{case_id}/{name}' for name in ASSESSMENT_FILES}:
            raise ValueError('current outputs cannot be their own evidence inputs')
        if b != source_binding(root, b['path'], locator=b['locator'], applicability=b['applicability']):
            raise ValueError('stale source-use binding')
    if not any(row['claim_ledger'] in {b['path'] for b in bindings} for row in evidence['eligible_runs']):
        raise ValueError('appraisal must bind an eligible reviewed claim ledger')
    numeric_claims = packet.get('numeric_claims', [])
    prior_numeric = scope / 'numeric-claims.json'
    if not packet.get('material_change', True) and prior_numeric.exists() and load(prior_numeric).get('claims') and 'numeric_claims' not in packet:
        raise ValueError('cosmetic appraisal must retain current numeric claims explicitly')
    if not packet.get('material_change', True):
        if bindings != cm.get('source_bindings'):
            raise ValueError('source applicability changes require a material revision')
        if 'economics_inputs' in packet and (not (scope / 'economics.json').exists() or packet['economics_inputs'] != load(scope / 'economics.json')['inputs']):
            raise ValueError('economic assumption changes require a material revision')
    # Refresh is explicit, not a silent inheritance of passed checkpoints.
    updated = invalidate(cm, reason) if packet.get('material_change', True) else copy.deepcopy(cm)
    if not packet.get('material_change', True):
        updated.update(manifest_revision=cm.get('manifest_revision', 0) + 1, updated_at=now())
    if version == 1 or packet.get('publication_status', 'progress') == 'progress':
        for key in ('appraisal_review', 'appraisal_reviewed_outputs'):
            updated.pop(key, None)
    if version == 1:
        updated.pop('appraisal_contract_version', None)
        updated.pop('appraisal_publication_status', None)
    updated['source_bindings'] = bindings
    if packet.get('material_change', True) and updated.get('insights', {}).get('state') == 'current':
        updated['insights']['state'] = 'update_pending'
    if 'comparison' not in packet:
        raise ValueError('appraisal requires a current comparison summary')
    if 'comparison' in packet:
        comparison = packet['comparison']
        if not isinstance(comparison, dict) or set(comparison) != {'summary', 'principal_uncertainty', 'next_action'} or any(not isinstance(v, str) or not v.strip() for v in comparison.values()):
            raise ValueError('comparison requires summary, principal_uncertainty and next_action')
        updated['comparison'] = {**comparison, 'assessment_revision': updated['assessment_revision']}
    try:
        from scripts.verify_numeric_claims import checked_claims, render_markers
    except ModuleNotFoundError:
        from verify_numeric_claims import checked_claims, render_markers
    numeric_texts = {**docs, **{'comparison.' + key: value for key, value in comparison.items()}}
    if version == 2:
        try:
            from scripts.publication_claims import check_numeric_citations
        except ModuleNotFoundError:
            from publication_claims import check_numeric_citations
        check_numeric_citations(numeric_texts, numeric_claims, packet.get('publication_claims', []))
    _, numeric_report = checked_claims(root, numeric_texts, numeric_claims, bindings)
    outputs = {f'cases/{case_id}/{name}': body for name, body in docs.items()}
    if 'numeric_claims' in packet or prior_numeric.exists():
        outputs[f'cases/{case_id}/numeric-claims.json'] = encoded(numeric_report)
    record = None
    if 'economics_inputs' in packet:
        try:
            from scripts.case_economics import calculate
        except ModuleNotFoundError:
            from case_economics import calculate
        record = calculate(packet['economics_inputs'])
        outputs[f'cases/{case_id}/economics.json'] = encoded(record)
    elif (scope / 'economics.json').exists():
        try:
            from scripts.case_economics import validate
        except ModuleNotFoundError:
            from case_economics import validate
        record = load(scope / 'economics.json')
        validate(record)
    if record:
        known = {b['path'] for b in bindings} | {b['path'] + '#' + b['locator'] for b in bindings}
        models = [record, *record['results'].get('scenarios', {}).values()]
        for model in models:
            for item in model['inputs'].get('provenance', {}).values():
                if item.get('status') == 'evidence_backed' and not set(item['source_refs']).issubset(known):
                    raise ValueError('economic evidence must bind a checked local source/locator')
        try:
            from scripts.economics_text import render
        except ModuleNotFoundError:
            from economics_text import render
        for key in ('summary', 'principal_uncertainty', 'next_action'):
            updated['comparison'][key] = render(packet['comparison'][key], record, packet.get('economics_input_digest'))
    for name in ('README.md', 'feasibility.md', 'business-case.md'):
        if name in docs and record:
            try:
                from scripts.economics_text import render
            except ModuleNotFoundError:
                from economics_text import render
            outputs[f'cases/{case_id}/{name}'] = render(docs[name], record, packet.get('economics_input_digest'))
            updated.setdefault('document_bindings', {})[name] = {'authored_digest': digest(docs[name].encode()),
                'economics_input_digest': packet.get('economics_input_digest'), 'model_input_digest': record['input_digest']}
            outputs[f'cases/{case_id}/{name}'] += '\n\nEconomics input digest: `' + record['input_digest'] + '`\n\nCalculated contribution per unit: ' + str(record['results']['contribution_per_unit']) + '. Required monthly sales: ' + str(record['results']['required_sales']) + '. Capacity meets target: ' + str(record['results']['capacity_meets_target']) + '. Unknowns remain unresolved; see economics.json.\n'
        elif name not in docs and packet.get('material_change', True) and (scope / name).exists():
            outputs[f'cases/{case_id}/{name}'] = '# Review required\n\nAssessment changed; refresh this document. Earlier findings are archived in project history.\n'
    for name in docs:
        outputs[f'cases/{case_id}/{name}'] = render_markers(outputs[f'cases/{case_id}/{name}'], numeric_report)
    for key in ('summary', 'principal_uncertainty', 'next_action'):
        updated['comparison'][key] = render_markers(updated['comparison'][key], numeric_report)
    if version == 2:
        try:
            from scripts.publication_claims import render as render_claims
        except ModuleNotFoundError:
            from publication_claims import render as render_claims
        rendered = render_claims(root, {**{name: outputs[f'cases/{case_id}/{name}'] for name in docs},
                                        **{'comparison.' + key: updated['comparison'][key]
                                           for key in ('summary', 'principal_uncertainty', 'next_action')}},
                                 packet.get('publication_claims', []), bindings)
        for name in docs:
            outputs[f'cases/{case_id}/{name}'] = rendered[name]
        for key in ('summary', 'principal_uncertainty', 'next_action'):
            updated['comparison'][key] = rendered['comparison.' + key]
        updated['appraisal_contract_version'] = 2
        updated['appraisal_publication_status'] = packet.get('publication_status', 'progress')
        from scripts.business_plan_render import financial_tables
        plan_body = outputs[f'cases/{case_id}/business-case.md'].replace('# Conditional business case', '# Business plan: ' + case_id, 1)
        plan_body = 'Evidence maturity: desk_research. Refresh against current case insights before execution.\n\n' + plan_body
        plan_body += '\n' + financial_tables(record)
        outputs[f'cases/{case_id}/business-plan.md'] = plan_body
        plan_record = {'schema_version': '1.0', 'case_id': case_id, 'state': 'appraisal_draft',
                       'assessment_revision': updated['assessment_revision'], 'evidence_maturity': 'desk_research',
                       'publication_status': 'progress', 'business_plan_sections': sections, 'source_bindings': bindings,
                       'insights_digest': None, 'economics_input_digest': record['input_digest'] if record else None,
                       'document_digest': digest(plan_body.encode())}
        outputs[f'cases/{case_id}/business-plan.json'] = encoded(plan_record)
        updated['case_business_plan'] = {'state': 'appraisal_draft', 'assessment_revision': updated['assessment_revision']}
        updated['case_plan_contract_version'] = 1

    if updated.get('insights', {}).get('state') == 'update_pending' and (scope / 'case_insights.md').is_file():
        outputs[f'cases/{case_id}/case_insights.md'] = pending_insights((scope / 'case_insights.md').read_text())
    updated.setdefault('events', []).append({'ts': now(), 'event': 'appraisal', 'decision_id': decision_id})
    outputs[f'cases/{case_id}/market_research/manifest.json'] = encoded(updated)
    if packet.get('material_change', True) and (m.get('selection') or {}).get('case_id') == case_id:
        outputs.update(mark_plan_review(root, 'Selected-case assessment changed.'))
    if version == 2:
        try:
            from scripts.publication_claims import bundle_digest, check_separate_review
        except ModuleNotFoundError:
            from publication_claims import bundle_digest, check_separate_review
        reviewed_outputs = {key: value for key, value in outputs.items()
                            if key.startswith(f'cases/{case_id}/') and not key.endswith('market_research/manifest.json')
                            and key != f'cases/{case_id}/case_insights.md'}
        economics_rel = f'cases/{case_id}/economics.json'
        if economics_rel not in reviewed_outputs and (scope / 'economics.json').is_file():
            reviewed_outputs[economics_rel] = (scope / 'economics.json').read_text()
        reviewed_outputs[f'cases/{case_id}/comparison.json'] = encoded(updated['comparison'])
        review_hash = bundle_digest(reviewed_outputs, bindings)
        if preview:
            return {'bundle_digest': review_hash, 'outputs': reviewed_outputs,
                    'reviewed_sources': sorted(b['path'] + '#' + b['digest'] for b in bindings)}
        if packet.get('publication_status', 'progress') == 'final':
            require_claim_challenge(root, case_id, bindings)
            check_separate_review(root, case_id, packet.get('independent_review'), review_hash, bindings,
                                  f'cases/{case_id}/market_research/appraisal/reviews/')
            updated['appraisal_review'] = packet['independent_review']
            updated['appraisal_reviewed_outputs'] = sorted(reviewed_outputs)
            outputs[f'cases/{case_id}/market_research/manifest.json'] = encoded(updated)
        elif packet.get('publication_status', 'progress') != 'progress':
            raise ValueError('appraisal publication status must be progress or final')
    elif preview:
        raise ValueError('legacy appraisal has no final-quality review bundle')
    return publish_locked(root, outputs, expected_revision=m['manifest_revision'], decision_id=decision_id, reason=reason, affected=[case_id])


PLAN_SECTIONS = ('business', 'customer_market', 'competitive_choice', 'product_revenue', 'acquisition_sales',
                 'delivery_team', 'finances', 'milestones_risks', 'funding_legal_ip')


def publish_business_plan(root, case_id, plan, decision_id, reason):
    root = Path(root).absolute()
    with project_lock(root):
        return _publish_business_plan(root, case_id, plan, decision_id, reason)


def prepare_business_plan(root, case_id, plan):
    root = Path(root).absolute()
    with project_lock(root):
        return _publish_business_plan(root, case_id, plan, 'preview', 'Prepare plan review', preview=True)


def _publish_business_plan(root, case_id, plan, decision_id, reason, *, preview=False):
    """Assemble one root plan from the existing structured strategy authority."""
    try:
        from scripts.strategy_review import validate_plan
    except ModuleNotFoundError:
        from strategy_review import validate_plan
    m = read_project(root)
    existing = safe(root, 'strategy/strategy-plan.json')
    prior_digest = digest(existing.read_bytes()) if existing.exists() else None
    if 'publication_base_digest' not in plan or plan['publication_base_digest'] != prior_digest:
        raise ValueError('business plan publication conflict; refresh the current plan digest')
    current = binding(root, case_id)
    if plan.get('execution_binding') != current:
        raise ValueError('stale or missing execution binding')
    errors = validate_plan(plan)
    if errors:
        raise ValueError('; '.join(errors))
    check_plan(root, plan)
    sections = plan.get('business_plan_sections', {})
    canonical = resolve(root, case_id) / 'business-plan.json'
    if canonical.is_file():
        from scripts.case_business_plan import current as current_case_plan
        case_plan = current_case_plan(root, case_id, require_final=plan.get('publication_status') == 'final' or plan.get('verdict') == 'commit')
        expected_case_plan = source_binding(root, str(canonical.relative_to(root)), locator='/business_plan_sections', applicability='Selected case business plan')
        if plan.get('case_plan_binding') != expected_case_plan or sections != case_plan['business_plan_sections']:
            raise ValueError('selected plan must derive from the current case business plan')
    if set(sections) != set(PLAN_SECTIONS):
        raise ValueError('business plan needs explicit coverage for every section')
    lines = ['# Business plan', '', 'Selected case: ' + case_id, '',
             'Selection generation: ' + str(current['selection_generation']),
             'Assessment revision: ' + str(current['assessment_revision']), '']
    econ_path = resolve(root, case_id) / 'economics.json'
    economics = load(econ_path) if econ_path.exists() else None
    try:
        from scripts.economics_text import render
    except ModuleNotFoundError:
        from economics_text import render
    version = plan.get('publication_contract_version', 1)
    if version not in {1, 2}:
        raise ValueError('unsupported business plan publication contract')
    all_bindings = list(plan.get('source_bindings', []))
    for section in sections.values():
        for item in section.get('source_bindings', []):
            if item not in all_bindings:
                all_bindings.append(item)
    if version == 2:
        try:
            from scripts.publication_claims import render as render_claims, bundle_digest, check_separate_review
        except ModuleNotFoundError:
            from publication_claims import render as render_claims, bundle_digest, check_separate_review
        if any(ref.get('document') not in {'section.' + key for key in PLAN_SECTIONS}
               for ref in plan.get('publication_claims', [])):
            raise ValueError('plan citation targets must be business plan sections')
    for key in PLAN_SECTIONS:
        section = sections[key]
        status = section.get('status')
        if status not in {'supported', 'provisional', 'missing', 'not_applicable'} or not section.get('text', '').strip():
            raise ValueError('section status and explanation required: ' + key)
        if status == 'supported' and not section.get('source_bindings'):
            raise ValueError('supported section needs source-use bindings: ' + key)
        for b in section.get('source_bindings', []):
            if b != source_binding(root, b['path'], locator=b['locator'], applicability=b['applicability']):
                raise ValueError('stale plan source: ' + key)
        section_text = render(section['text'], economics, section.get('economics_input_digest'))
        if version == 2:
            relevant = [ref for ref in plan.get('publication_claims', []) if ref.get('document') == 'section.' + key]
            section_text = render_claims(root, {'section.' + key: section_text}, relevant, all_bindings)['section.' + key]
        lines += ['## ' + key.replace('_', ' ').title(), '', 'Status: ' + status, '', section_text, '']
    econ_path = resolve(root, case_id) / 'economics.json'
    if econ_path.exists():
        try:
            from scripts.case_economics import validate
        except ModuleNotFoundError:
            from case_economics import validate
        economics = load(econ_path)
        validate(economics)
        from scripts.business_plan_render import financial_tables
        lines += [financial_tables(economics)]
    rendered_plan = '\n'.join(lines)
    if version == 2:
        review_hash = bundle_digest({'strategy/business-plan.md': rendered_plan}, all_bindings)
        if preview:
            return {'bundle_digest': review_hash, 'document': rendered_plan,
                    'reviewed_sources': sorted(b['path'] + '#' + b['digest'] for b in all_bindings)}
        if plan.get('publication_status', 'progress') == 'final':
            require_claim_challenge(root, case_id, all_bindings)
            check_separate_review(root, case_id, plan.get('independent_review'), review_hash, all_bindings,
                                  f'strategy/reviews/{case_id}/')
        elif plan.get('publication_status', 'progress') != 'progress':
            raise ValueError('plan publication status must be progress or final')
    elif preview:
        raise ValueError('legacy plan has no final-quality review bundle')
    return publish_locked(root, {'strategy/business-plan.md': rendered_plan, 'strategy/strategy-plan.json': encoded(plan)},
                   expected_revision=m['manifest_revision'], decision_id=decision_id, reason=reason, affected=[case_id])


def invalidate(manifest, reason):
    m = copy.deepcopy(manifest)
    m['assessment_revision'] += 1
    if m.get('case_business_plan'):
        m['case_business_plan']['state'] = 'update_pending'
    m['manifest_revision'] = m.get('manifest_revision', 0) + 1
    m['updated_at'] = now()
    for stage in m.get('stages', {}).values():
        if stage.get('status') == 'passed':
            stage.update(status='blocked', gate_result='not_run', blocked_reason='review_required: ' + reason)
    m['open_blockers'] = ['review_required: ' + reason]
    return m


def mark_plan_review(root, reason):
    outputs = {}
    if safe(root, 'strategy/business-plan.md').exists():
        outputs['strategy/business-plan.md'] = '# Business plan\n\nReview required: ' + reason + '\n'
    path = safe(root, 'strategy/strategy-plan.json')
    if path.exists():
        plan = load(path)
        plan['review_required'] = reason
        for section in plan.get('business_plan_sections', {}).values():
            if section.get('status') == 'supported':
                section['status'] = 'provisional'
            section['text'] = 'Review required: ' + reason + '\n\n' + section.get('text', '')
        outputs['strategy/strategy-plan.json'] = encoded(plan)
    return outputs


def correct(root, case_ids, reason, decision_id, *, source_path=None):
    m = read_project(root)
    targets = set(case_ids)
    if source_path:
        safe(root, source_path)
        plan_path = safe(root, 'strategy/strategy-plan.json')
        if plan_path.exists():
            plan = load(plan_path)
            if any(b['path'] == source_path for section in plan.get('business_plan_sections', {}).values()
                   for b in section.get('source_bindings', [])):
                consumer = plan.get('execution_binding', {}).get('case_id')
                if consumer in m['cases'] and not m['cases'][consumer].get('retired'):
                    targets.add(consumer)
        for case_id in m['cases']:
            cm = case_manifest(root, case_id)
            bs = list(cm.get('source_bindings', []))
            for stage in cm.get('stages', {}).values():
                bs.extend(stage.get('source_bindings', []))
            bs.extend(insights_bindings(root, cm))
            if any(b['path'] == source_path for b in bs):
                targets.add(case_id)
    outputs = {}
    for case_id in sorted(targets):
        resolve(root, case_id)
        cm = invalidate(case_manifest(root, case_id), reason)
        if cm.get('insights', {}).get('state') == 'current':
            cm['insights']['state'] = 'update_pending'
        cm.setdefault('events', []).append({'ts': now(), 'event': 'correction', 'decision_id': decision_id})
        outputs[f'cases/{case_id}/market_research/manifest.json'] = encoded(cm)
        withdrawn = set()
        for name in ('README.md', 'feasibility.md', 'business-case.md'):
            path = resolve(root, case_id) / name
            if path.exists():
                outputs[f'cases/{case_id}/{name}'] = '# Review required\n\n' + reason + '\n\nPrevious findings are archived in project history.\n'
                withdrawn.add(name)
        numeric_path = resolve(root, case_id) / 'numeric-claims.json'
        if withdrawn and numeric_path.is_file():
            prior_numeric = load(numeric_path)
            retained = [claim for claim in prior_numeric.get('claims', []) if claim.get('document') not in withdrawn]
            if len(retained) != len(prior_numeric.get('claims', [])):
                outputs[f'cases/{case_id}/numeric-claims.json'] = encoded({
                    **prior_numeric, 'claims': retained,
                    'verified_count': sum(claim['check_status'] == 'verified' for claim in retained),
                    'unverified_count': sum(claim['check_status'] == 'unverified' for claim in retained)})
        insight_path = resolve(root, case_id) / 'case_insights.md'
        if insight_path.is_file() and cm.get('insights', {}).get('state') == 'update_pending':
            outputs[f'cases/{case_id}/case_insights.md'] = pending_insights(insight_path.read_text())
    selection = m.get('selection')
    if selection and selection['case_id'] in targets:
        outputs.update(mark_plan_review(root, reason))
    publish(root, outputs, expected_revision=m['manifest_revision'], decision_id=decision_id,
            reason=reason, affected=sorted(targets))


def gate_commands(workspace, case_id):
    """Complete sparring commands (placeholders in angle brackets) for starting or declining a gate."""
    where = f'--workspace {shlex.quote(str(workspace))} --case {shlex.quote(case_id)}'
    return (f'python3 scripts/sparring.py open {where} --kind gate --question "<question>" --position "<position>" '
            f'--stop-condition "<stop condition>"',
            f'python3 scripts/sparring.py decline-gate {where} --reason "<founder reason>"')


def _gate_note(args, shown):
    """Check the sparring gate before select writes anything; return the sentence for the decision reason."""
    from scripts import sparring  # sparring imports this module
    case, round_id = args.case, args.gate_round
    where = f'--workspace {shlex.quote(str(shown))} --case {shlex.quote(case)}'
    opener, decliner = gate_commands(shown, case)
    offer = f'Open a new gate with `{opener}` or decline it with `{decliner}`, then select with the round it prints.'
    rounds = [r for r in sparring.read_log(args.workspace, case)['rounds'] if r['kind'] == 'gate']
    latest = rounds[-1] if rounds else None
    given = next((r for r in rounds if r['id'] == round_id), None) if round_id else None
    if latest is None:
        raise ValueError((f'{case} has no gate round {round_id}. ' if round_id else
                          'Selecting a case needs an argued or declined gate round. ') + offer)
    lead, lid = '', latest['id']
    if round_id and given is None:
        lead = f'{case} has no gate round {round_id}. '
    elif given is not None and given is not latest:
        lead = f'Gate round {round_id} is superseded by {lid}. '
    elif not round_id:
        lead = 'Selecting a case needs an argued or declined gate round. '
    if not latest['declined'] and latest['status'] == 'open':
        raise ValueError(lead + f'Round {lid} has no evidence yet: save the strongest counter-evidence under market_research/ '
                         f'and run `python3 scripts/sparring.py reveal {where} --round {lid} '
                         f'--result "<what the evidence says>" --source <saved file>`.')
    if not latest['declined'] and latest['status'] == 'revealed':
        raise ValueError(lead + f'Round {lid} is revealed but not closed: ask the founder and run `python3 scripts/sparring.py '
                         f'close {where} --round {lid} --decision <continue|change|stop> --reason "<founder reason>"`.')
    if read_project(args.workspace).get('used_gate_rounds', {}).get(case) == lid:
        raise ValueError(lead + f'Round {lid} already supported a selection of {case}. ' + offer)
    try:
        sparring.gate_ready(args.workspace, case, lid)
    except ValueError as exc:
        raise ValueError(lead + f'{exc}. ' + offer) from exc
    if given is not latest:
        raise ValueError(lead + f'Round {lid} can be used: repeat the select command with `--gate-round {lid}`.')
    return f'Argument declined in {lid}.' if latest['declined'] else f'Argued in {lid}.'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['init', 'add', 'rename', 'select', 'clear', 'correct', 'recover', 'show', 'appraise', 'plan', 'insights', 'record-question', 'register-research', 'assumptions', 'experiment-plan', 'experiment-approve', 'experiment-start', 'experiment-close', 'prepare-appraisal', 'prepare-plan', 'case-plan', 'prepare-case-plan'])
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--case', default='')
    parser.add_argument('--title', default='')
    parser.add_argument('--configuration', default='')
    parser.add_argument('--decision-id', default='')
    parser.add_argument('--reason', default='')
    parser.add_argument('--source', default=None)
    parser.add_argument('--gate-round', default=None, help='Closed or declined sparring gate round (select only).')
    parser.add_argument('--experiment', default='', help='Experiment card id for approve, start and close.')
    parser.add_argument('--input', type=Path, help='Authored appraisal or structured strategy JSON; results are calculated.')
    parser.add_argument('--out', type=Path, help='Fresh directory for exact rendered review bundle.')
    args = parser.parse_args(argv)
    try:
        shown_workspace = args.workspace
        if args.gate_round is not None and args.action != 'select':
            raise ValueError('--gate-round applies only to select')
        if args.action not in {'recover', 'show'} and (args.workspace / PROJECT).exists() and load(args.workspace / PROJECT).get('controller_kind') == 'umbrella':
            args.workspace = safe(args.workspace, read_project(args.workspace)['subprojects']['business']['path'])
        if args.action == 'init':
            from scripts import project_repo
            with project_repo.creating(args.workspace):
                initialize(args.workspace, args.title or args.workspace.name)
        elif args.action == 'add':
            add_case(args.workspace, args.case, args.title or args.case)
        elif args.action == 'rename':
            rename_case(args.workspace, args.case, args.title, args.decision_id, args.reason)
        elif args.action in {'select', 'clear'}:
            reason = args.reason.strip()
            if not reason:
                raise ValueError('decision reason required')
            gate_round = None
            if args.action == 'select':
                if not args.case:
                    raise ValueError('--case is required for select')
                resolve(args.workspace, args.case)
                if read_project(args.workspace).get('last_selection_decision_id') != args.decision_id:
                    if safe(args.workspace, f'history/decisions/{args.decision_id}.md').exists():
                        raise ValueError(f'Decision ID {args.decision_id} was used by an earlier decision. Choose a new --decision-id.')
                    note = _gate_note(args, shown_workspace)
                    reason = reason + ('' if reason[-1] in '.!?' else '.') + ' ' + note
                    gate_round = args.gate_round
            select(args.workspace, args.case if args.action == 'select' else '', args.configuration, args.decision_id,
                   reason, gate_round)
        elif args.action == 'correct':
            correct(args.workspace, [args.case] if args.case else [], args.reason, args.decision_id, source_path=args.source)
        elif args.action == 'recover':
            print(recover(args.workspace))
        elif args.action == 'record-question':
            if args.input is None:
                raise ValueError('--input required')
            record_question(args.workspace, args.case, load(args.input), args.decision_id, args.reason)
        elif args.action == 'register-research':
            if args.input is None:
                raise ValueError('--input required')
            register_research_assignment(args.workspace, args.case, load(args.input), args.decision_id, args.reason)
        elif args.action == 'assumptions':
            if args.input is None:
                raise ValueError('--input required')
            print(json.dumps(publish_assumptions(args.workspace, args.case, load(args.input), args.decision_id, args.reason)['riskiest']))
        elif args.action == 'experiment-plan':
            if args.input is None:
                raise ValueError('--input required')
            print(experiment_plan(args.workspace, args.case, load(args.input), args.decision_id, args.reason)['id'])
        elif args.action in {'experiment-approve', 'experiment-start'}:
            card = experiment_transition(args.workspace, args.case, args.experiment, args.action.split('-')[1], args.decision_id, args.reason)
            print(card['status'])
            if args.action == 'experiment-approve':
                for line in _approval_lines(args.workspace, args.case, card):
                    print(line)
        elif args.action == 'experiment-close':
            if args.input is None:
                raise ValueError('--input required')
            print(experiment_close(args.workspace, args.case, args.experiment, load(args.input), args.decision_id, args.reason)['status'])
        elif args.action == 'insights':
            if args.input is None:
                raise ValueError('--input required')
            publish_insights(args.workspace, args.case, load(args.input), args.decision_id, args.reason)
        elif args.action in {'appraise', 'plan', 'case-plan'}:
            if args.input is None:
                raise ValueError('--input required')
            if args.action == 'case-plan':
                from scripts.case_business_plan import publish as function
            else:
                function = publish_assessment if args.action == 'appraise' else publish_business_plan
            function(args.workspace, args.case, load(args.input), args.decision_id, args.reason)
        elif args.action in {'prepare-appraisal', 'prepare-plan', 'prepare-case-plan'}:
            if args.input is None or args.out is None:
                raise ValueError('--input and --out required')
            out = args.out.absolute()
            if out.exists():
                raise ValueError('review output directory must be fresh')
            if args.action == 'prepare-case-plan':
                from scripts.case_business_plan import publish
                function = lambda root, cid, data: publish(root, cid, data, 'preview', 'Prepare case plan', preview=True)
            else:
                function = prepare_assessment if args.action == 'prepare-appraisal' else prepare_business_plan
            bundle = function(args.workspace, args.case, load(args.input))
            out.mkdir(parents=True)
            if 'outputs' in bundle:
                for path, body in bundle['outputs'].items():
                    target = out / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(body if isinstance(body, bytes) else body.encode())
                bundle = {key: value for key, value in bundle.items() if key != 'outputs'}
            else:
                (out / 'business-plan.md').write_text(bundle.pop('document'))
            (out / 'review-bundle.json').write_text(encoded(bundle))
            print(encoded({'status': 'prepared', 'output': str(out), **bundle}))
            return 0
        print(encoded(read_project(args.workspace)))
        return 0
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
