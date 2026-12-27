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
    assert out.returncode == 2 and 'sparring.py reveal' in out.stderr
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


# ---- review round 1 ----
import re
import shlex

from scripts import subprojects


def sel(p, scope='One scope', decision='choose-a', reason='Founder chose A.', *extra, case='a'):
    args = ['select', '--workspace', str(p), '--case', case, '--configuration', scope, '--decision-id', decision, *extra]
    if reason is not None:
        args += ['--reason', reason]
    return run('case_workspace.py', *args)


def test_blank_or_missing_reason_is_refused_even_with_a_gate(tmp_path):
    p = topic(tmp_path); rid = closed_gate(p); before = c.read_project(p)
    for reason in ('', '   ', None):
        out = sel(p, 'One scope', 'choose-a', reason, '--gate-round', rid)
        assert out.returncode == 2 and 'reason' in out.stderr
    assert c.read_project(p) == before


def test_reason_without_a_full_stop_does_not_run_on(tmp_path):
    p = topic(tmp_path)
    assert sel(p, 'S', 'choose-a', 'Founder chose A', '--gate-round', closed_gate(p)).returncode == 0
    assert 'Founder chose A. Argued in R-001.' in (p / 'history/decisions/choose-a.md').read_text()


def test_a_gate_round_supports_one_selection(tmp_path):
    p = topic(tmp_path); rid = closed_gate(p)
    assert sel(p, 'X', 'one', 'r', '--gate-round', rid).returncode == 0
    out = sel(p, 'Totally different', 'two', 'r', '--gate-round', rid)
    assert out.returncode == 2 and 'already' in out.stderr and 'decline-gate' in out.stderr
    assert c.read_project(p)['selection']['configuration'] == 'X'
    assert run('case_workspace.py', 'clear', '--workspace', str(p), '--decision-id', 'clr', '--reason', 'Paused.').returncode == 0
    out = sel(p, 'Third', 'three', 'r', '--gate-round', rid)
    assert out.returncode == 2 and 'already' in out.stderr      # survives clear
    # a fresh round authorises a fresh selection
    r2 = s.decline_gate(p, 'a', reason='Decided.')
    assert sel(p, 'Third', 'three', 'r', '--gate-round', r2['id']).returncode == 0


def test_used_round_check_applies_to_python_callers_too(tmp_path):
    p = topic(tmp_path); rid = closed_gate(p)
    c.select(p, 'a', 'X', 'one', 'r', gate_round=rid)
    with pytest.raises(ValueError, match='already'):
        c.select(p, 'a', 'Y', 'two', 'r', gate_round=rid)
    assert c.select(p, 'a', 'X', 'one', 'r', gate_round=rid)['selection']['configuration'] == 'X'


def test_unknown_case_and_missing_case_report_only_that(tmp_path):
    p = topic(tmp_path)
    for case in ('nope', ''):
        out = sel(p, 'S', 'd', 'r', case=case)
        assert out.returncode == 2 and 'sparring.py' not in out.stderr and '--gate-round' not in out.stderr


def test_open_round_is_told_to_reveal_not_to_open_another(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **GATE)
    out = sel(p, 'S', 'd', 'r', '--gate-round', r['id'])
    assert 'sparring.py reveal' in out.stderr and f'--round {r["id"]}' in out.stderr and 'sparring.py open' not in out.stderr


def test_revealed_round_is_told_to_close(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **GATE); s.reveal(p, 'a', r['id'], result='x', sources=[SRC])
    out = sel(p, 'S', 'd', 'r', '--gate-round', r['id'])
    assert 'sparring.py close' in out.stderr and f'--round {r["id"]}' in out.stderr and 'sparring.py open' not in out.stderr


def test_stopped_latest_round_offers_a_new_round_or_decline(tmp_path):
    p = topic(tmp_path); old = closed_gate(p)
    r = s.open_round(p, 'a', **GATE); s.reveal(p, 'a', r['id'], result='x', sources=[SRC])
    s.close_round(p, 'a', r['id'], decision='stop', reason='No.')
    out = sel(p, 'S', 'd', 'r', '--gate-round', r['id'])
    assert 'stop' in out.stderr and 'decline-gate' in out.stderr and 'sparring.py open' in out.stderr
    out = sel(p, 'S', 'd', 'r', '--gate-round', old)
    assert f'superseded by {r["id"]}' in out.stderr and 'decline-gate' in out.stderr


def test_another_cases_round_is_not_accepted(tmp_path):
    p = topic(tmp_path); c.add_case(p, 'b', 'B'); rid = closed_gate(p)       # R-001 exists for a only
    out = sel(p, 'S', 'd', 'r', '--gate-round', rid, case='b')
    assert out.returncode == 2 and 'no gate round' in out.stderr and 'decline-gate' in out.stderr and '--case b' in out.stderr
    assert c.read_project(p)['selection'] is None


def test_umbrella_workspace(tmp_path):
    root = tmp_path / 'umb'; business = subprojects.start(root, 'business', 'Topic')
    c.add_case(business, 'a', 'A')
    out = sel(root, 'S', 'd', 'r')
    assert out.returncode == 2 and 'sparring.py open' in out.stderr and str(root) in out.stderr
    r = s.decline_gate(business, 'a', reason='Decided.')
    assert sel(root, 'S', 'd', 'r', '--gate-round', r['id']).returncode == 0
    assert c.read_project(business)['selection']['case_id'] == 'a'
    assert 'Argument declined in R-001.' in (business / 'history/decisions/d.md').read_text()


def test_decision_id_reused_for_a_different_choice_conflicts(tmp_path):
    p = topic(tmp_path); rid = closed_gate(p)
    assert sel(p, 'X', 'd', 'r', '--gate-round', rid).returncode == 0
    out = sel(p, 'Other', 'd', 'r', '--gate-round', rid)
    assert out.returncode == 2 and 'conflict' in out.stderr


def commands(text):
    return [m for m in re.findall(r'`([^`]+)`', text) if m.startswith('python3 scripts/')]


def fill(command, values):
    for key, value in values.items():
        command = command.replace(key, value)
    assert '<' not in command, command
    argv = shlex.split(command)
    return subprocess.run([sys.executable, *argv[1:]], cwd=REPO, capture_output=True, text=True)


def test_printed_commands_walk_from_no_gate_to_a_selection(tmp_path, monkeypatch):
    monkeypatch.setattr(routing, 'ROOT', tmp_path)
    monkeypatch.setattr(workspace, 'ROOT', tmp_path)
    umbrella = tmp_path / 'projects/topic'
    p = workspace.create_project_workspace('Topic', str(umbrella), 'Seg')
    c.add_case(p, 'a', 'A')
    (p / SRC).parent.mkdir(parents=True, exist_ok=True)
    (p / SRC).write_text(json.dumps({'link': 'https://example.com/t'}))
    # router
    with pytest.raises(ValueError) as exc:
        routing.route_request('GTM', project='topic', case_id='a', intent='gtm-strategy',
                              task_scope='strategy', check_skill='positioning-gtm')
    router_cmds = commands(str(exc.value))
    assert any('sparring.py open' in x for x in router_cmds) and any('decline-gate' in x for x in router_cmds)
    # the router names projects/topic relative to the repo; point it at the temp workspace
    def go(cmd, **values):
        return fill(re.sub(r'(?<![/\w])projects/topic', str(umbrella), cmd), values)
    opener = next(x for x in router_cmds if 'sparring.py open' in x)
    assert go(opener, **{'<question>': 'Continue?', '<position>': 'Pilots.', '<stop condition>': 'None by March'}).returncode == 0
    # select now guides: open round -> reveal
    chosen = next(x for x in router_cmds if 'case_workspace.py select' in x)
    values = {'<chosen scope>': 'One scope', '<id>': 'choose-a', '<founder decision>': 'Founder chose A.', 'R-00N': 'R-001'}
    out = go(chosen, **values); assert out.returncode == 2
    reveal = commands(out.stderr)[0]
    out = go(reveal, **{'<what the evidence says>': 'Pilots are friends.', '<saved file>': SRC}); assert out.returncode == 0, out.stderr
    out = go(chosen, **values); assert out.returncode == 2
    close = commands(out.stderr)[0]
    out = go(close, **{'<continue|change|stop>': 'continue', '<founder reason>': 'Go on.'}); assert out.returncode == 0, out.stderr
    assert go(chosen, **values).returncode == 0
    assert c.read_project(p)['selection']['case_id'] == 'a'
    # no usable round: select's own message gives runnable open and decline commands
    out = go(chosen.replace(' --gate-round R-00N', ''), **{**values, '<id>': 'choose-b'})
    assert out.returncode == 2
    cmds = commands(out.stderr)
    assert go(next(x for x in cmds if 'sparring.py open' in x), **{'<question>': 'Again?', '<position>': 'P.', '<stop condition>': 'S'}).returncode == 0
    assert go(next(x for x in router_cmds if 'decline-gate' in x), **{'<founder reason>': 'Decided.'}).returncode == 0
    assert 'Decided.' in json.dumps(s.read_log(p, 'a'))
    out = go(chosen.replace('R-00N', 'R-003'), **{**values, '<id>': 'choose-c'})
    assert out.returncode == 0, out.stderr


# ---- review round 2: guidance follows the latest gate round ----
def newer_declined(p):
    return s.decline_gate(p, 'a', reason='Decided.')['id']


def test_superseded_open_round_points_at_the_usable_latest(tmp_path):
    p = topic(tmp_path); old = s.open_round(p, 'a', **GATE)['id']; new = newer_declined(p)
    out = sel(p, 'S', 'd', 'r', '--gate-round', old)
    assert out.returncode == 2 and f'superseded by {new}' in out.stderr and f'--gate-round {new}' in out.stderr
    assert 'sparring.py reveal' not in out.stderr and 'sparring.py close' not in out.stderr


def test_superseded_revealed_round_points_at_the_usable_latest(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **GATE); s.reveal(p, 'a', r['id'], result='x', sources=[SRC])
    new = newer_declined(p)
    out = sel(p, 'S', 'd', 'r', '--gate-round', r['id'])
    assert f'superseded by {new}' in out.stderr and f'--gate-round {new}' in out.stderr and 'sparring.py close' not in out.stderr


def test_superseded_closed_round_points_at_the_usable_latest(tmp_path):
    p = topic(tmp_path); old = closed_gate(p); new = newer_declined(p)
    out = sel(p, 'S', 'd', 'r', '--gate-round', old)
    assert f'superseded by {new}' in out.stderr and f'--gate-round {new}' in out.stderr


def test_superseded_round_with_open_latest_gets_the_reveal_command(tmp_path):
    p = topic(tmp_path); old = closed_gate(p); new = s.open_round(p, 'a', **GATE)['id']
    out = sel(p, 'S', 'd', 'r', '--gate-round', old)
    assert f'superseded by {new}' in out.stderr and f'sparring.py reveal' in out.stderr and f'--round {new}' in out.stderr


def test_no_round_given_while_an_argument_is_in_progress(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **GATE)
    out = sel(p, 'S', 'd', 'r')
    assert out.returncode == 2 and 'sparring.py reveal' in out.stderr and f'--round {r["id"]}' in out.stderr
    assert 'sparring.py open' not in out.stderr
    s.reveal(p, 'a', r['id'], result='x', sources=[SRC])
    out = sel(p, 'S', 'd', 'r')
    assert 'sparring.py close' in out.stderr and 'sparring.py open' not in out.stderr


def test_no_round_given_while_the_latest_is_usable(tmp_path):
    p = topic(tmp_path); rid = closed_gate(p)
    out = sel(p, 'S', 'd', 'r')
    assert out.returncode == 2 and f'--gate-round {rid}' in out.stderr and 'sparring.py open' not in out.stderr


def test_unknown_round_follows_the_latest(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **GATE)
    out = sel(p, 'S', 'd', 'r', '--gate-round', 'R-099')
    assert 'no gate round R-099' in out.stderr and 'sparring.py reveal' in out.stderr and 'sparring.py open' not in out.stderr


def test_old_decision_id_with_a_fresh_round_asks_for_a_new_id(tmp_path):
    p = topic(tmp_path)
    assert sel(p, 'X', 'd1', 'r', '--gate-round', closed_gate(p)).returncode == 0
    assert sel(p, 'Y', 'd2', 'r', '--gate-round', newer_declined(p)).returncode == 0
    out = sel(p, 'Z', 'd1', 'r', '--gate-round', newer_declined(p))
    assert out.returncode == 2 and 'new --decision-id' in out.stderr
