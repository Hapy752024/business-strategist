"""Selecting a case needs a closed or declined gate round of the sparring log."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import case_workspace as c
from scripts import route_workflow as routing
from scripts import sparring as s
from scripts.evidence_scout import workspace

REPO = Path(__file__).resolve().parents[1]
SRC = 'market_research/serper.json'
GATE = dict(kind='gate', question='Continue?', position='Two paid pilots.', stop_condition='No third by March.')


def topic(tmp_path):
    p = tmp_path / 'topic'
    c.initialize(p, 'Topic')
    c.add_case(p, 'a', 'A')
    (p / SRC).parent.mkdir(parents=True, exist_ok=True)
    (p / SRC).write_text(json.dumps({'link': 'https://example.com/t'}))
    return p


def run(script, *args):
    return subprocess.run([sys.executable, str(REPO / 'scripts' / script), *args], cwd=REPO,
                          capture_output=True, text=True)


def select(p, *extra, decision='choose-a'):
    return run('case_workspace.py', 'select', '--workspace', str(p), '--case', 'a', '--configuration', 'One scope',
               '--decision-id', decision, '--reason', 'Founder chose A.', *extra)


def closed_gate(p):
    r = s.open_round(p, 'a', **GATE)
    s.reveal(p, 'a', r['id'], result='Pilots are friends.', sources=[SRC])
    s.close_round(p, 'a', r['id'], decision='continue', reason='Go on.')
    return r['id']


def test_select_without_gate_round_is_refused_and_writes_nothing(tmp_path):
    p = topic(tmp_path); before = c.read_project(p)
    out = select(p)
    assert out.returncode == 2
    assert 'sparring.py open' in out.stderr and 'decline-gate' in out.stderr
    assert c.read_project(p) == before


def test_select_with_open_round_is_refused(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **GATE); before = c.read_project(p)
    out = select(p, '--gate-round', r['id'])
    assert out.returncode == 2 and 'not closed' in out.stderr
    assert c.read_project(p) == before


def test_select_after_argued_gate_records_it(tmp_path):
    p = topic(tmp_path)
    assert select(p, '--gate-round', closed_gate(p)).returncode == 0
    assert c.read_project(p)['selection']['case_id'] == 'a'
    assert 'Argued in R-001.' in (p / 'history/decisions/choose-a.md').read_text()


def test_select_after_declined_gate_records_it(tmp_path):
    p = topic(tmp_path); r = s.decline_gate(p, 'a', reason='I have decided.')
    assert select(p, '--gate-round', r['id']).returncode == 0
    assert 'Argument declined in R-001.' in (p / 'history/decisions/choose-a.md').read_text()


def test_repeating_the_same_select_stays_idempotent(tmp_path):
    p = topic(tmp_path); rid = closed_gate(p)
    assert select(p, '--gate-round', rid).returncode == 0
    revision = c.read_project(p)['manifest_revision']
    assert select(p, '--gate-round', rid).returncode == 0
    assert c.read_project(p)['manifest_revision'] == revision


def test_gate_round_on_other_actions_is_an_error(tmp_path):
    p = topic(tmp_path)
    out = run('case_workspace.py', 'clear', '--workspace', str(p), '--gate-round', 'R-001',
              '--decision-id', 'x', '--reason', 'x')
    assert out.returncode == 2 and '--gate-round' in out.stderr


def test_clear_needs_no_gate(tmp_path):
    p = topic(tmp_path); assert select(p, '--gate-round', closed_gate(p)).returncode == 0
    out = run('case_workspace.py', 'clear', '--workspace', str(p), '--decision-id', 'clear-a', '--reason', 'Paused.')
    assert out.returncode == 0 and c.read_project(p)['selection'] is None


def test_router_command_for_unselected_case_names_the_flag(tmp_path, monkeypatch):
    monkeypatch.setattr(routing, 'ROOT', tmp_path)
    monkeypatch.setattr(workspace, 'ROOT', tmp_path)
    business = workspace.create_project_workspace('Topic', 'projects/topic', 'Seg')
    c.add_case(business, 'a', 'A')
    with pytest.raises(ValueError, match=r'case_workspace\.py select .*--gate-round R-00N'):
        routing.route_request('GTM', project='topic', case_id='a', intent='gtm-strategy',
                              task_scope='strategy', check_skill='positioning-gtm')
