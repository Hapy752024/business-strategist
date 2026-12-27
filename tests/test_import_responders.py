"""Responder import: per-variant funnel counts, unmapped reporting, identity stripping."""
import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.evidence_scout import import_responders as imp

ROOT = Path(__file__).resolve().parents[1]
PRESETS = imp.load_presets()


def rows():
    return [
        {'email': 'ana@example.org', 'name': 'Ana', 'variant': 'V1', 'channel': 'linkedin', 'stage': 'booked'},
        {'email': 'bo@example.org', 'name': 'Bo', 'variant': 'V1', 'channel': 'linkedin', 'stage': 'signed_up'},
        {'email': 'cy@example.org', 'name': 'Cy', 'variant': 'V2', 'channel': 'reddit', 'stage': 'interviewed'},
    ]


def test_import_counts_per_variant_channel():
    responders, counts, unmapped = imp.import_rows(rows(), PRESETS['generic_csv'], {'V1', 'V2'})
    assert unmapped == []
    assert counts['V1']['linkedin']['responded'] == 2 and counts['V1']['linkedin']['booked'] == 1
    assert counts['V2']['reddit']['attended'] == 1 and counts['V2']['reddit']['booked'] == 1
    assert counts['V2']['reddit']['usable_incident'] == 0
    assert len(responders) == 3


def test_import_reports_unmapped_rows():
    data = rows() + [{'email': 'x@example.org', 'variant': 'V9', 'channel': 'ads', 'stage': 'booked'},
                     {'email': 'y@example.org', 'variant': 'V1', 'channel': '', 'stage': 'booked'},
                     {'email': 'z@example.org', 'variant': 'V1', 'channel': 'ads', 'stage': 'mystery'}]
    responders, counts, unmapped = imp.import_rows(data, PRESETS['generic_csv'], {'V1', 'V2'})
    assert [u['reason'] for u in unmapped] == ['unknown variant V9', 'missing channel', 'unknown stage mystery']
    assert 'ads' not in counts.get('V1', {})
    assert len(responders) == 3


def test_import_strips_identity_fields():
    responders, _, _ = imp.import_rows(rows(), PRESETS['generic_csv'], {'V1', 'V2'})
    text = json.dumps(responders)
    assert 'example.org' not in text and 'Ana' not in text
    assert all(set(r) == {'id', 'variant', 'source', 'stage', 'segment_fit'} for r in responders)
    assert responders[0]['id'].startswith('R-') and responders[0]['id'] == imp.import_rows(rows(), PRESETS['generic_csv'], {'V1', 'V2'})[0][0]['id']


def test_import_refuses_a_source_inside_a_project_folder(tmp_path):
    from scripts import case_workspace as c
    ws = tmp_path / 'ws'
    c.initialize(ws, 'W')
    inside = ws / 'signups.csv'
    inside.write_text('email,variant,channel,stage\nana@example.com,V1,ads,booked\n')
    outside = tmp_path / 'link.csv'
    outside.symlink_to(inside)
    real = tmp_path / 'real.csv'
    real.write_text(inside.read_text())
    link_in = ws / 'link-in.csv'
    link_in.symlink_to(real)
    card, ledger, out = tmp_path / 'card.json', tmp_path / 'responders.json', tmp_path / 'r.json'
    card.write_text(json.dumps({'variants': ['V1'], 'responders_ref': None}))
    ledger.write_text('[]')
    for source in (inside, outside, link_in, ROOT / 'projects/some-topic/signups.csv'):
        done = subprocess.run([sys.executable, str(ROOT / 'scripts/evidence_scout/import_responders.py'), '--card', str(card),
                               '--source', str(source), '--preset', 'generic_csv', '--out', str(out), '--responders', str(ledger)],
                              capture_output=True, text=True)
        assert done.returncode == 2 and 'outside projects/' in done.stderr and 'history' in done.stderr and 'ana@example.com' not in done.stderr
        assert not out.exists() and ledger.read_text() == '[]' and not (tmp_path / 'responders.salt').exists()


def test_presets_cover_named_sources():
    assert {'generic_csv', 'growthbook', 'posthog'} <= set(PRESETS)


def test_import_cli_writes_result_and_appends_responders(tmp_path):
    source = tmp_path / 'signups.csv'
    with source.open('w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=['email', 'name', 'variant', 'channel', 'stage'])
        writer.writeheader(); writer.writerows(rows())
    ledger = tmp_path / 'responders.json'; ledger.write_text('[]\n')
    card = tmp_path / 'experiment-card.json'
    card.write_text(json.dumps({'variants': ['V1', 'V2'], 'responders_ref': {'path': str(ledger), 'digest': 'x' * 64}}))
    out = tmp_path / 'result.json'
    done = subprocess.run([sys.executable, str(ROOT / 'scripts/evidence_scout/import_responders.py'), '--card', str(card),
                           '--source', str(source), '--preset', 'generic_csv', '--out', str(out), '--responders', str(ledger)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    result = json.loads(out.read_text())
    assert result['interpretation'] is None and result['counts']['V1']['linkedin']['booked'] == 1
    assert len(json.loads(ledger.read_text())) == 3


def test_import_cli_fails_on_unmapped(tmp_path):
    source = tmp_path / 's.json'
    source.write_text(json.dumps([{'variant': 'V9', 'channel': 'ads', 'stage': 'booked'}]))
    card = tmp_path / 'card.json'; card.write_text(json.dumps({'variants': ['V1'], 'responders_ref': None}))
    done = subprocess.run([sys.executable, str(ROOT / 'scripts/evidence_scout/import_responders.py'), '--card', str(card),
                           '--source', str(source), '--preset', 'generic_csv', '--out', str(tmp_path / 'r.json')],
                          capture_output=True, text=True)
    assert done.returncode == 1 and 'unknown variant V9' in done.stderr


def test_posthog_nested_fields():
    data = [{'distinct_id': 'u1', 'event': 'booking_confirmed',
             'properties': {'$feature_flag_response': 'V1', 'utm_source': 'newsletter'}}]
    _, counts, unmapped = imp.import_rows(data, PRESETS['posthog'], {'V1'})
    assert unmapped == [] and counts['V1']['newsletter']['booked'] == 1


def test_flat_dotted_key_wins():
    assert imp._field({'a.b': 1, 'a': {'b': 2}}, 'a.b') == 1


def test_event_export_counts_each_person_once_at_furthest_stage():
    events = [{'distinct_id': 'u1', 'event': e, 'properties': {'$feature_flag_response': 'V1', 'utm_source': 'ads'}}
              for e in ('$pageview', 'cta_clicked', 'booking_confirmed')]
    responders, counts, unmapped = imp.import_rows(events, PRESETS['posthog'], {'V1'})
    assert unmapped == [] and len(responders) == 1 and responders[0]['stage'] == 'booked'
    assert counts['V1']['ads']['exposed'] == 1 and counts['V1']['ads']['booked'] == 1


@pytest.mark.parametrize('preset,row,click,signup', [
    ('generic_csv', lambda s: {'email': 'a@example.org', 'variant': 'V1', 'channel': 'ads', 'stage': s}, 'clicked', 'signed_up'),
    ('growthbook', lambda s: {'user_id': 'u1', 'variation_id': 'V1', 'utm_source': 'ads', 'event': s}, 'cta_click', 'signup'),
    ('posthog', lambda s: {'distinct_id': 'u1', 'event': s, 'properties': {'$feature_flag_response': 'V1', 'utm_source': 'ads'}},
     'cta_clicked', 'signup_submitted')])
def test_a_click_is_not_a_response_but_a_signup_is(preset, row, click, signup):
    people, counts, unmapped = imp.import_rows([row(click)], PRESETS[preset], {'V1'})
    assert unmapped == [] and people[0]['stage'] == 'clicked'
    assert (counts['V1']['ads']['clicked'], counts['V1']['ads']['responded']) == (1, 0)
    _, counts, _ = imp.import_rows([row(click), row(signup)], PRESETS[preset], {'V1'})
    assert (counts['V1']['ads']['clicked'], counts['V1']['ads']['responded']) == (1, 1)


def test_founder_summary_names_clicks_and_signups_apart():
    from scripts import case_workspace as c
    stage = {'clicked': 40, 'responded': 8, 'booked': 2}
    assert c.response_summary({'result': {'counts': {'V1': {'ads': stage}}}}) == '40 clicked, 8 signed up, 2 booked'
    old = {'responded': 48, 'booked': 2}
    assert c.response_summary({'result': {'counts': {'V1': {'ads': old}}}}) == '48 responded (clicks and signups), 2 booked'


def test_growthbook_control_variant_zero_is_counted():
    rows_ = [{'user_id': 'u1', 'variation_id': 0, 'utm_source': 'ads', 'event': 'signup'}]
    _, counts, unmapped = imp.import_rows(rows_, PRESETS['growthbook'], {'0'})
    assert unmapped == [] and counts['0']['ads']['responded'] == 1


def test_pseudonym_is_salted_and_segment_fit_whitelisted():
    data = [dict(rows()[0], segment_fit='Ana, CFO at Acme'), dict(rows()[1], segment_fit='fit')]
    a, _, _ = imp.import_rows(data, PRESETS['generic_csv'], {'V1', 'V2'}, salt='s1')
    b, _, _ = imp.import_rows(data, PRESETS['generic_csv'], {'V1', 'V2'}, salt='s2')
    import hashlib
    assert a[0]['id'] != b[0]['id'] and a[0]['id'] != 'R-' + hashlib.sha256(b'ana@example.org').hexdigest()[:12]
    assert [r['segment_fit'] for r in a] == ['unresolved', 'fit']


def test_import_cli_default_ledger_resolves_in_workspace(tmp_path):
    from scripts import case_workspace as c
    ws = tmp_path / 'ws'
    c.initialize(ws, 'W'); c.add_case(ws, 'a', 'A')
    kit_dir = ws / 'cases/a/market_research/smoke'; kit_dir.mkdir(parents=True)
    (kit_dir / 'responders.json').write_text('[]\n')
    card = kit_dir / 'experiment-card.json'
    card.write_text(json.dumps({'variants': ['V1', 'V2'],
                                'responders_ref': {'path': 'cases/a/market_research/smoke/responders.json', 'digest': 'x' * 64}}))
    source = tmp_path / 's.json'; source.write_text(json.dumps(rows()))
    done = subprocess.run([sys.executable, str(ROOT / 'scripts/evidence_scout/import_responders.py'), '--card', str(card),
                           '--source', str(source), '--preset', 'generic_csv', '--out', str(tmp_path / 'r.json')],
                          capture_output=True, text=True, cwd=str(ROOT))
    assert done.returncode == 0, done.stderr
    assert len(json.loads((kit_dir / 'responders.json').read_text())) == 3
    assert (kit_dir / 'responders.salt').is_file()
    assert not (ROOT / 'cases').exists()


def run_import(tmp_path, people, ledger):
    """Import (email, stage, segment_fit) rows through the command into ``ledger``."""
    source, card, out = tmp_path / 's.json', tmp_path / 'card.json', tmp_path / 'r.json'
    source.write_text(json.dumps([{'email': e, 'variant': 'V1', 'channel': 'ads', 'stage': stage, 'segment_fit': fit}
                                  for e, stage, fit in people]))
    card.write_text(json.dumps({'variants': ['V1'], 'responders_ref': None}))
    return subprocess.run([sys.executable, str(ROOT / 'scripts/evidence_scout/import_responders.py'), '--card', str(card),
                           '--source', str(source), '--preset', 'generic_csv', '--out', str(out), '--responders', str(ledger)],
                          capture_output=True, text=True)


def test_second_import_advances_known_people_and_keeps_later_data(tmp_path):
    ledger = tmp_path / 'responders.json'
    first = [('ana@example.org', 'signed_up', ''), ('bo@example.org', 'booked', 'fit'), ('cy@example.org', 'signed_up', ''),
             ('di@example.org', 'signed_up', '')]
    done = run_import(tmp_path, first, ledger)
    assert done.returncode == 0 and 'new people: 4, known people changed: 0' in done.stdout, done.stderr
    people = json.loads(ledger.read_text())
    people[2].update(stage='usable_incident', segment_fit='out_of_segment', note='Lost a client in May.')
    ledger.write_text(json.dumps(people))
    second = [('ana@example.org', 'booked', 'fit'), ('bo@example.org', 'signed_up', 'unresolved'),
              ('cy@example.org', 'interviewed', 'fit'), ('di@example.org', 'signed_up', ''), ('ed@example.org', 'signed_up', '')]
    done = run_import(tmp_path, second, ledger)
    assert done.returncode == 0 and 'new people: 1, known people changed: 1' in done.stdout, done.stderr
    assert done.stdout.splitlines()[0] == str(tmp_path / 'r.json')
    now = json.loads(ledger.read_text())
    assert [p['id'] for p in now[:4]] == [p['id'] for p in people] and len(now) == 5
    assert (now[0]['stage'], now[0]['segment_fit']) == ('booked', 'fit')
    assert now[1] == people[1] and now[2] == people[2] and now[3] == people[3]


def test_hand_written_stage_is_never_replaced(tmp_path):
    ledger = tmp_path / 'responders.json'
    run_import(tmp_path, [('ana@example.org', 'signed_up', '')], ledger)
    people = json.loads(ledger.read_text())
    people[0]['stage'] = 'second interview'
    ledger.write_text(json.dumps(people))
    assert 'known people changed: 0' in run_import(tmp_path, [('ana@example.org', 'booked', '')], ledger).stdout
    assert json.loads(ledger.read_text()) == people


@pytest.mark.parametrize('salt', [None, '', '\0' * 33], ids=['missing', 'empty', 'zeroed'])
def test_ledger_with_people_but_no_salt_is_refused(tmp_path, salt):
    ledger, salt_file = tmp_path / 'responders.json', tmp_path / 'responders.salt'
    run_import(tmp_path, [('ana@example.org', 'signed_up', '')], ledger)
    (tmp_path / 'r.json').unlink()
    salt_file.unlink() if salt is None else salt_file.write_text(salt)
    before = ledger.read_bytes()
    done = run_import(tmp_path, [('ana@example.org', 'booked', '')], ledger)
    assert done.returncode == 2 and 'counted twice' in done.stderr and str(salt_file) in done.stderr
    assert 'Nothing was imported' in done.stderr and 'ana@' not in done.stderr
    assert ledger.read_bytes() == before and not (tmp_path / 'r.json').exists()
    assert salt_file.exists() is (salt is not None) and (salt is None or salt_file.read_text() == salt)


def test_rows_without_an_id_are_never_followed_between_imports(tmp_path):
    ledger = tmp_path / 'responders.json'
    done = run_import(tmp_path, [('', 'signed_up', ''), ('bo@example.org', 'signed_up', '')], ledger)
    assert done.returncode == 0 and '1 row had no id' in done.stdout, done.stderr
    before = json.loads(ledger.read_text())
    done = run_import(tmp_path, [('', 'booked', 'fit'), ('bo@example.org', 'booked', ''), ('', 'booked', '')], ledger)
    assert '2 rows had no id' in done.stdout and 'cannot be followed between imports' in done.stdout
    assert 'known people changed: 1' in done.stdout
    after = json.loads(ledger.read_text())
    assert after[0] == before[0] and after[1]['stage'] == 'booked'
    assert 'had no id' not in run_import(tmp_path, [('bo@example.org', 'booked', '')], ledger).stdout
