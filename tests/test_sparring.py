"""Sparring log: predictions, gate arguments and commitments, recorded without edits."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from scripts import case_workspace as c
from scripts import sparring as s

URL = 'https://example.com/thread'
SRC = 'market_research/serper.json'   # topic() also writes this file: {"link": URL}
PRED = dict(kind='prediction', question='Reply rate?', position='Brokers will answer.')
REPO = Path(__file__).resolve().parents[1]


def topic(tmp_path):
    p = tmp_path / 'topic'
    c.initialize(p, 'Topic')
    c.add_case(p, 'a', 'A')
    f = p / SRC
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({'link': URL}))
    return p


def test_prediction_cannot_be_opened_half_filled(tmp_path):
    with pytest.raises(ValueError, match='confidence'):
        s.open_round(topic(tmp_path), 'a', **PRED, prediction='30%')


def test_declined_prediction_still_reveals(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    assert r['declined'] is True
    assert s.reveal(p, 'a', r['id'], result='4%', sources=[SRC])['status'] == 'revealed'


def test_reveal_without_evidence_needs_a_stated_gap(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='Weak demand.')
    gap = 'Searched Reddit and Serper; no broker posts found.'
    assert s.reveal(p, 'a', r['id'], result='Not checked.', coverage_gap=gap)['coverage_gap'] == gap


def test_url_must_come_from_a_saved_retrieval(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='not found'):
        s.reveal(p, 'a', r['id'], result='4%', sources=[SRC], urls=['https://made-up.example'])
    assert s.reveal(p, 'a', r['id'], result='4%', sources=[SRC], urls=[URL])['urls'] == [URL]


def test_url_alone_without_a_source_is_rejected(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='4%', urls=[URL], coverage_gap='Nothing saved.')


def test_url_prefix_of_a_longer_address_is_not_proof(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research/long.json').write_text(json.dumps({'link': 'https://example.com/abc'}))
    with pytest.raises(ValueError, match='not found'):
        s.reveal(p, 'a', r['id'], result='4%', sources=['market_research/long.json'], urls=['https://example.com/a'])
    (p / 'market_research/long.json').write_text('See https://example.com/a, and more. Also https://example.com/a.')
    s.reveal(p, 'a', r['id'], result='4%', sources=['market_research/long.json'], urls=['https://example.com/a'])


def test_url_with_escaped_slashes_is_found(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research/esc.json').write_text('{"link": "https:\\/\\/example.com\\/a"}')
    s.reveal(p, 'a', r['id'], result='4%', sources=['market_research/esc.json'], urls=['https://example.com/a'])


def test_own_experiment_result_is_a_source_but_the_log_is_not(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    card = p / 'cases/a/experiments/E-one.json'; card.parent.mkdir(exist_ok=True); card.write_text('{"id": "E-one"}')
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='6 bookings', sources=['cases/a/sparring-log.json'])
    s.reveal(p, 'a', r['id'], result='6 bookings', sources=['cases/a/experiments/E-one.json'])


@pytest.mark.parametrize('bad', ['/etc/passwd', 'market_research/../project-manifest.json', 'market_research',
                                 'project-manifest.json', 'cases/b/x.json', 'market_research/empty.json',
                                 'market_research/zero.json', 'market_research/out.json', '  '])
def test_bad_source_paths_are_rejected(tmp_path, bad):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research/empty.json').write_bytes(b'')
    (p / 'market_research/zero.json').write_bytes(b'\0' * 20)
    outside = tmp_path / 'outside.json'; outside.write_text('{"x": 1}')
    os.symlink(outside, p / 'market_research/out.json')
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='4%', sources=[bad])


def test_missing_source_is_rejected(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='4%', sources=['market_research/nope.json'])


def test_text_arguments_must_not_be_blank(tmp_path):
    p = topic(tmp_path)
    with pytest.raises(ValueError, match='question'):
        s.open_round(p, 'a', kind='prediction', question='  ', position='x')
    r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='result'):
        s.reveal(p, 'a', r['id'], result=' ', sources=[SRC])
    with pytest.raises(ValueError, match='action'):
        s.commit_to(p, 'a', action=' ', due='2027-01-15', stop_if='x')
    assert s.read_log(p, 'a')['rounds'][0]['status'] == 'open'


def test_declined_gate_is_ready_but_marked(tmp_path):
    p = topic(tmp_path); r = s.decline_gate(p, 'a', reason='I have decided.')
    assert r['declined'] is True and r['status'] == 'closed' and r['reason'] == 'I have decided.'
    assert s.gate_ready(p, 'a', r['id'])['declined'] is True


def test_interviewing_contacts_needs_a_reason(tmp_path):
    p = topic(tmp_path)
    ask = dict(action='Interview three contacts', due='2027-01-15', stop_if='none had the problem', method='other_interview')
    with pytest.raises(ValueError, match='smoke test'): s.commit_to(p, 'a', **ask)
    s.commit_to(p, 'a', **ask, why_not_smoke_test='Only 20 possible buyers exist.')


def test_commitment_rejects_bad_date_and_method(tmp_path):
    p = topic(tmp_path)
    ok = dict(action='Call five brokers', stop_if='fewer than 2 replies')
    for due in ('15-01-2027', '2027-02-30', 'soon'):
        with pytest.raises(ValueError, match='due'): s.commit_to(p, 'a', due=due, **ok)
    with pytest.raises(ValueError, match='method'): s.commit_to(p, 'a', due='2027-01-15', method='guess', **ok)


def test_resolve_commitment_once_with_an_observation(tmp_path):
    p = topic(tmp_path)
    cm = s.commit_to(p, 'a', action='Call five brokers', due='2027-01-15', stop_if='fewer than 2 replies')
    with pytest.raises(ValueError, match='observed'): s.resolve_commitment(p, 'a', cm['id'], outcome='done', observed=' ')
    with pytest.raises(ValueError, match='outcome'): s.resolve_commitment(p, 'a', cm['id'], outcome='maybe', observed='x')
    assert s.resolve_commitment(p, 'a', cm['id'], outcome='done', observed='3 replied')['status'] == 'resolved'
    with pytest.raises(ValueError, match='open'): s.resolve_commitment(p, 'a', cm['id'], outcome='dropped', observed='x')
    with pytest.raises(ValueError, match='unknown'): s.resolve_commitment(p, 'a', 'C-009', outcome='done', observed='x')


def test_reveal_twice_is_rejected_and_prediction_survives(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED, prediction='30%', confidence=80)
    s.reveal(p, 'a', r['id'], result='4%', sources=[SRC])
    with pytest.raises(ValueError, match='open'):
        s.reveal(p, 'a', r['id'], result='30%', sources=[SRC])
    saved = s.read_log(p, 'a')['rounds'][0]
    assert (saved['prediction'], saved['confidence'], saved['result']) == ('30%', 80, '4%')


def test_close_needs_a_revealed_round_and_a_valid_decision(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='revealed'): s.close_round(p, 'a', r['id'], decision='continue', reason='x')
    s.reveal(p, 'a', r['id'], result='4%', sources=[SRC])
    with pytest.raises(ValueError, match='decision'): s.close_round(p, 'a', r['id'], decision='maybe', reason='x')
    assert s.close_round(p, 'a', r['id'], decision='change', reason='Lower reach.')['status'] == 'closed'
    with pytest.raises(ValueError, match='revealed'): s.close_round(p, 'a', r['id'], decision='stop', reason='x')


def test_confidence_must_be_an_integer_from_0_to_100(tmp_path):
    p = topic(tmp_path)
    for bad in (101, -1, 50.5, True):
        with pytest.raises(ValueError, match='confidence'): s.open_round(p, 'a', **PRED, prediction='30%', confidence=bad)


def test_gate_needs_a_stop_condition(tmp_path):
    with pytest.raises(ValueError, match='stop_condition'):
        s.open_round(topic(tmp_path), 'a', kind='gate', question='Continue?', position='Two pilots.')


def test_gate_ready_needs_a_closed_non_stop_gate(tmp_path):
    p = topic(tmp_path)
    r = s.open_round(p, 'a', kind='gate', question='Continue?', position='Two paid pilots.', stop_condition='No third by March.')
    with pytest.raises(ValueError): s.gate_ready(p, 'a', r['id'])
    s.reveal(p, 'a', r['id'], result='Both pilots are friends.', sources=[SRC])
    s.close_round(p, 'a', r['id'], decision='stop', reason='Agreed.')
    with pytest.raises(ValueError, match='stop'): s.gate_ready(p, 'a', r['id'])


def test_gate_ready_rejects_gap_only_argument_and_accepts_sourced_one(tmp_path):
    p = topic(tmp_path)
    gate = dict(kind='gate', question='Continue?', position='Two paid pilots.', stop_condition='No third by March.')
    r = s.open_round(p, 'a', **gate)
    s.reveal(p, 'a', r['id'], result='Not checked.', coverage_gap='Searched Serper; nothing came back.')
    s.close_round(p, 'a', r['id'], decision='continue', reason='Go on.')
    with pytest.raises(ValueError, match='source'): s.gate_ready(p, 'a', r['id'])
    r2 = s.open_round(p, 'a', **gate)
    s.reveal(p, 'a', r2['id'], result='Pilots are friends.', sources=[SRC])
    s.close_round(p, 'a', r2['id'], decision='change', reason='Narrow it.')
    assert s.gate_ready(p, 'a', r2['id'])['decision'] == 'change'
    pr = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='gate'): s.gate_ready(p, 'a', pr['id'])


def test_zeroed_log_is_reported_and_not_overwritten(tmp_path):
    p = topic(tmp_path); f = p / 'cases/a/sparring-log.json'; f.write_bytes(b'\0' * 40)
    with pytest.raises(ValueError, match='unreadable'): s.open_round(p, 'a', **PRED)
    assert f.read_bytes() == b'\0' * 40


@pytest.mark.parametrize('content', ['not json', '{"schema_version": 1}', '[]',
                                     '{"schema_version": 1, "case_id": "b", "rounds": [], "commitments": []}'])
def test_invalid_or_foreign_log_is_unreadable(tmp_path, content):
    p = topic(tmp_path); f = p / 'cases/a/sparring-log.json'; f.write_text(content)
    with pytest.raises(ValueError, match='unreadable sparring log'): s.read_log(p, 'a')
    assert f.read_text() == content


def test_read_log_without_a_log_is_empty_and_writes_nothing(tmp_path):
    p = topic(tmp_path)
    assert s.read_log(p, 'a') == {'schema_version': 1, 'case_id': 'a', 'rounds': [], 'commitments': []}
    assert not (p / 'cases/a/sparring-log.json').exists()
    with pytest.raises(ValueError, match='unknown'): s.read_log(p, 'nope')


def test_parallel_commitments_both_survive(tmp_path):
    p = topic(tmp_path)
    add = lambda n: s.commit_to(p, 'a', action=f'Call broker {n}', due='2027-01-15', stop_if='no reply')
    with ThreadPoolExecutor(2) as pool: list(pool.map(add, [1, 2]))
    assert [c['id'] for c in s.read_log(p, 'a')['commitments']] == ['C-001', 'C-002']


def test_log_does_not_touch_case_state(tmp_path):
    p = topic(tmp_path); before = (p / 'project-manifest.json').read_bytes()
    s.commit_to(p, 'a', action='Call five brokers', due='2027-01-15', stop_if='fewer than 2 replies')
    assert (p / 'project-manifest.json').read_bytes() == before
    assert not (p / 'history/pending.json').exists()


def cli(*args):
    return subprocess.run([sys.executable, str(REPO / 'scripts/sparring.py'), *args], cwd=REPO,
                          capture_output=True, text=True)


def test_cli_open_prediction_prints_record_and_instruction(tmp_path):
    p = topic(tmp_path)
    out = cli('open', '--workspace', str(p), '--case', 'a', '--kind', 'prediction', '--question', 'Reply rate?',
              '--position', 'Brokers will answer.', '--prediction', '30%', '--confidence', '80')
    assert out.returncode == 0, out.stderr
    assert out.stdout.splitlines()[-1] == 'Show the founder these recorded words. Reveal the result only in your next reply.'
    assert json.loads(out.stdout.rsplit('\n', 2)[0])['id'] == 'R-001'
    shown = cli('show', '--workspace', str(p), '--case', 'a')
    assert shown.returncode == 0 and json.loads(shown.stdout)['rounds'][0]['prediction'] == '30%'


def test_cli_unknown_case_exits_2_with_one_line(tmp_path):
    out = cli('show', '--workspace', str(topic(tmp_path)), '--case', 'nope')
    assert out.returncode == 2 and len(out.stderr.strip().splitlines()) == 1
