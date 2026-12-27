"""Default validation path: web evidence, a small disclosed smoke test, then interviews with its responders."""
import csv
import fnmatch
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import case_workspace as c
from scripts import route_workflow as routing
from scripts.evidence_scout import build_smoke_test_kit as kit
from scripts.evidence_scout import workspace
from scripts.validate_case_artifacts import load_library, validate_card, validate_library
from scripts.validate_case_insights import CHANGE_TRIGGER, register_blocks
from test_experiment_cards import draft, result

REPO = Path(__file__).resolve().parents[1]
LEARNING = 'Learning test: recruits people to interview. It cannot pass or fail demand.'
PAGE = dict(project='topic', intent='validation-page', task_scope='execution',
            check_skill='brand-website-designer-builder')
OLD_NAME, NEW_NAME = 'budget-approval.json', 'budget.approval.json'


@pytest.fixture
def business(tmp_path, monkeypatch):
    monkeypatch.setattr(routing, 'ROOT', tmp_path)
    monkeypatch.setattr(workspace, 'ROOT', tmp_path)
    root = workspace.create_project_workspace('Topic', 'projects/topic', 'Seg')
    c.add_case(root, 'a', 'A')
    c.publish_assumptions(root, 'a', {'revision': 1, 'owner_module': 'idea-grill', 'entries': [{
        'id': 'A-pay', 'statement': 'Owners pay for monthly bookkeeping help.', 'type': 'desirability',
        'importance': 'critical', 'status': 'unknown', 'evidence_refs': [], 'counter_evidence_refs': [],
        'confidence_note': 'Not checked.'}]}, 'seed', 'seed register')
    return root


def budget_ref(root, name=NEW_NAME):
    relative = f'cases/a/market_research/smoke/{name}'
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'status': 'approved', 'approved_by': 'founder', 'approved_at': '2026-12-27'}))
    return {'path': relative, 'digest': c.digest(path.read_bytes())}


def plan(root, library_id='message-smoke-test', name=NEW_NAME, **extra):
    return c.experiment_plan(root, 'a', draft(library_id=library_id, authorization_refs=[budget_ref(root, name)], **extra),
                             'plan-1', 'plan')


def approve(root):
    return c.experiment_transition(root, 'a', 'E-one', 'approve', 'approve-1', 'budget approved')


def edit_card(root, change):
    path = root / 'cases/a/experiments/E-one.json'
    card = json.loads(path.read_text())
    change(card)
    path.write_text(c.encoded(card))


def page(request='Build the smoke test page', case_id='a', **extra):
    return routing.route_request(request, case_id=case_id, **{**PAGE, **extra})


def blocked(request='Build the smoke test page', case_id='a', **extra):
    """The message of a blocked page route, whether the router raises or returns a blocked packet."""
    try:
        packet = page(request, case_id, **extra)
    except ValueError as exc:
        return str(exc)
    assert packet.get('gate_blocked') is True, packet['reason']
    assert 'experiment_card' not in packet or packet.get('gate_route_id') not in (None, 'validation-page')
    return packet['reason']


def commands(message):
    return re.findall(r'`(python3 scripts/[^`]+)`', message)


def follow_route(message, intent):
    """Run the routing command a message offers through the router, exactly as printed."""
    argv = shlex.split(next(x for x in commands(message) if f'--intent {intent} ' in x))[2:]
    options = dict(zip(argv[1::2], argv[2::2]))
    return routing.route_request(argv[0], intent=options['--intent'], task_scope=options['--task-scope'],
                                 check_skill=options['--check-skill'], project=options['--project'],
                                 case_id=options['--case'])


# ---- the page route ----

def test_page_without_a_card_is_blocked_and_names_the_smoke_test_way_in(business):
    message = blocked()
    assert 'case is not selected' in message and 'case_workspace.py select' in message  # the present message stays
    packet = follow_route(message, 'smoke-test-design')
    assert packet['route_id'] == 'smoke-test-design' and not packet.get('gate_blocked')


def test_page_with_a_planned_card_names_the_approval_command(business):
    plan(business)
    offered = [x for x in commands(blocked()) if 'experiment-approve' in x]
    assert len(offered) == 1
    argv = shlex.split(offered[0])[2:]
    argv[argv.index('--workspace') + 1] = str(business)
    assert c.main(argv) == 0
    assert page()['experiment_card'] == 'E-one'


@pytest.mark.parametrize('running', [False, True])
@pytest.mark.parametrize('library_id', ['message-smoke-test', 'priced-fake-door'])
def test_approved_or_running_card_opens_the_page_for_an_unselected_case(business, library_id, running):
    plan(business, library_id)
    approve(business)
    if running:
        c.experiment_transition(business, 'a', 'E-one', 'start', 'start-1', 'start')
    packet = page()
    assert not packet.get('gate_blocked')
    assert packet['experiment_card'] == 'E-one' and packet['case_context']['case_id'] == 'a'
    assert c.read_project(business)['selection'] is None
    assert 'references/smoke-test.md' in packet['required_references']


@pytest.mark.parametrize('change', [
    lambda card: card.update(kill_rule='Fewer than 1 booking from 200 visitors.'),
    lambda card: card.pop('purpose'),
    lambda card: card.pop('variants'),
], ids=['kill rule', 'purpose removed', 'field missing'])
def test_card_edited_after_planning_does_not_open_the_page(business, change):
    plan(business, purpose='learning')
    approve(business)
    assert page()['experiment_card'] == 'E-one'
    edit_card(business, change)
    assert 'case is not selected' in blocked()


def test_other_experiment_types_do_not_open_the_page(business):
    plan(business, 'feasibility-check')
    approve(business)
    assert 'case is not selected' in blocked()


def test_closed_card_does_not_open_the_page(business):
    plan(business)
    approve(business)
    c.experiment_close(business, 'a', 'E-one', result(0, 0, 'stop', []), 'close-1', 'close')
    assert 'case is not selected' in blocked()


def test_unreadable_card_keeps_the_present_check(business):
    plan(business)
    approve(business)
    (business / 'cases/a/experiments/E-one.json').write_text('{')
    assert 'case is not selected' in blocked()


def test_card_needs_an_explicit_case_and_opens_only_its_own(business):
    plan(business)
    approve(business)
    c.add_case(business, 'b', 'B')
    assert 'case is not selected' in blocked(case_id='')
    assert 'case is not selected' in blocked(case_id='b')


def test_selected_case_without_card_keeps_the_strategy_plan_check(business):
    c.select(business, 'a', 'One scope', 'choose-a', 'Founder chose A.')
    message = blocked()
    assert 'strategy/strategy-plan.json' in message
    assert follow_route(message, 'smoke-test-design')['route_id'] == 'smoke-test-design'
    plan(business)
    approve(business)
    message = blocked(case_id='')  # the card exists; only the explicit case is missing
    assert follow_route(message, 'validation-page')['experiment_card'] == 'E-one'


def test_approved_card_does_not_open_other_routes(business):
    plan(business)
    approve(business)
    for intent, skill, scope in (('gtm-strategy', 'positioning-gtm', 'strategy'),
                                 ('website-build', 'brand-website-designer-builder', 'execution')):
        with pytest.raises(ValueError, match='case is not selected') as caught:
            routing.route_request('Go', project='topic', case_id='a', intent=intent, task_scope=scope, check_skill=skill)
        assert 'smoke' not in str(caught.value)


def test_request_that_also_names_a_full_website_stays_blocked_with_a_working_command(business):
    plan(business)
    approve(business)
    message = blocked('Build a landing page')
    assert 'website-build' in message
    assert follow_route(message, 'validation-page')['experiment_card'] == 'E-one'


# ---- budget approval file ----

def approval_file(root, name=NEW_NAME):
    return root / f'cases/a/market_research/smoke/{name}'


def set_status(path, status, **extra):
    path.write_text(json.dumps({**json.loads(path.read_text()), 'status': status, **extra}))


def refused(reason):
    """The page is blocked by the present check, names ``reason`` and offers a command that runs."""
    message = blocked()
    assert 'case is not selected' in message and reason in message
    assert follow_route(message, 'smoke-test-design')['route_id'] == 'smoke-test-design'


@pytest.mark.parametrize('founder_approved,reason', [(False, 'is not approved'), (True, 'changed after')])
def test_status_edited_by_hand_does_not_open_the_page(business, founder_approved, reason):
    ref = budget_ref(business)
    set_status(approval_file(business), 'pending')
    c.experiment_plan(business, 'a', draft(library_id='message-smoke-test', authorization_refs=[ref]), 'plan-1', 'plan')
    if founder_approved:  # but experiment-approve never ran
        set_status(approval_file(business), 'approved')
    edit_card(business, lambda card: card.update(status='approved'))
    refused(reason)


def test_library_id_edited_by_hand_does_not_open_the_page(business):
    c.experiment_plan(business, 'a', draft(library_id='unit-economics-run'), 'plan-1', 'plan')
    approve(business)
    edit_card(business, lambda card: card.update(library_id='message-smoke-test'))
    refused('names no budget approval')


@pytest.mark.parametrize('running', [False, True])
@pytest.mark.parametrize('break_it,reason', [
    (lambda path: path.unlink(), 'is missing'),
    (lambda path: set_status(path, 'approved', requested_amount=5000), 'changed after'),
    (lambda path: set_status(path, 'pending'), 'is not approved'),
    (lambda path: path.write_text('{'), 'is not approved'),
    (lambda path: path.write_text('[]'), 'is not approved'),
], ids=['deleted', 'amount raised', 'back to pending', 'unreadable', 'not an object'])
def test_page_closes_when_the_approval_no_longer_holds(business, break_it, reason, running):
    plan(business)
    approve(business)
    if running:
        c.experiment_transition(business, 'a', 'E-one', 'start', 'start-1', 'start')
    assert page()['experiment_card'] == 'E-one'
    break_it(approval_file(business))
    refused(reason)


@pytest.mark.parametrize('change,reason', [
    (lambda card: card['authorization_refs'][0].pop('digest'), 'has no digest'),
    (lambda card: card.update(authorization_refs=[]), 'names no budget approval'),
    (lambda card: card.update(authorization_refs=['x']), 'is missing'),
    (lambda card: card['authorization_refs'][0].update(path='../outside.json'), 'is missing'),
    (lambda card: card['authorization_refs'].append({'path': 'cases/a/none.json', 'digest': 'a' * 64}), 'is missing'),
], ids=['no digest', 'no reference', 'malformed', 'outside the project', 'second one missing'])
def test_broken_approval_reference_does_not_open_the_page(business, change, reason):
    plan(business)
    approve(business)
    edit_card(business, change)
    refused(reason)


def test_planned_replacement_is_offered_and_opens_after_a_broken_approval(business):
    plan(business)
    approve(business)
    set_status(approval_file(business), 'approved', requested_amount=5000)
    ref = {'path': 'cases/a/market_research/smoke/budget.approval.json', 'digest': 'a' * 64}
    c.experiment_plan(business, 'a', draft(exp_id='E-two', library_id='message-smoke-test', authorization_refs=[ref]),
                      'plan-2', 'new budget')
    message = blocked()
    assert 'changed after' in message and '--experiment E-two ' in message
    c.experiment_transition(business, 'a', 'E-two', 'approve', 'approve-2', 'approve')
    assert page()['experiment_card'] == 'E-two'  # the broken E-one is skipped


def test_old_approval_name_keeps_working(business):
    plan(business, name=OLD_NAME)
    assert approve(business)['authorization_refs'][0]['path'].endswith('/' + OLD_NAME)
    assert page()['experiment_card'] == 'E-one'


def test_approval_name_is_covered_by_the_write_and_edit_deny_rules(tmp_path):
    out = build_kit(tmp_path)
    assert json.loads((out / NEW_NAME).read_text())['status'] == 'pending'
    assert not (out / OLD_NAME).exists()
    card = json.loads((out / 'experiment-card.json').read_text())
    assert card['authorization_refs'][0]['path'].endswith('/' + NEW_NAME)
    assert OLD_NAME not in (out / 'smoke-test-plan.md').read_text()
    deny = json.loads((REPO / '.claude/settings.json').read_text())['permissions']['deny']
    for tool in ('Write', 'Edit'):
        patterns = [m.group(1) for rule in deny if (m := re.fullmatch(tool + r'\((.+)\)', rule))]
        assert any(fnmatch.fnmatch(str(out / NEW_NAME), p) for p in patterns)
        assert not any(fnmatch.fnmatch(str(out / OLD_NAME), p) for p in patterns)


# ---- learning tests ----

def build_kit(tmp_path, **extra):
    run = tmp_path / 'run'
    run.mkdir()
    (run / 'summary.json').write_text(json.dumps({'topic': 'bookkeeping delays'}))
    return kit.build(**{**dict(run_dir=run, experiment_id='E-kit', assumption_ids=['A-pay'],
                               library_id='message-smoke-test', offer='Books in 48 hours', segment='solo owners',
                               p_low=0.02, p_high=0.05, out_dir=tmp_path / 'smoke'), **extra})


def test_learning_kit_has_one_variant_and_states_its_limit(tmp_path):
    out = build_kit(tmp_path, purpose='learning')
    card = json.loads((out / 'experiment-card.json').read_text())
    text = (out / 'smoke-test-plan.md').read_text()
    assert card['purpose'] == 'learning' and card['variants'] == ['V1']
    assert len(json.loads((out / 'message-variants.json').read_text())) == 1
    assert validate_card(card, load_library(REPO)) == []
    assert LEARNING in text and '463 qualified visitors per variant' in text
    assert 'Pass threshold' not in text and 'We reconsider if fewer' not in text and 'Fewer than' not in card['kill_rule']
    assert 'below the sample plan' not in text  # a small test always is


def test_decision_kit_is_unchanged_and_purpose_is_checked(tmp_path):
    out = build_kit(tmp_path)
    card = json.loads((out / 'experiment-card.json').read_text())
    assert 'purpose' not in card and card['variants'] == ['V1', 'V2', 'V3']
    text = (out / 'smoke-test-plan.md').read_text()
    assert LEARNING not in text and 'Pass threshold: 70 booked in total' in text
    with pytest.raises(ValueError, match='purpose'):
        kit.build(run_dir=tmp_path / 'run', experiment_id='E-x', assumption_ids=['A-pay'], library_id='message-smoke-test',
                  offer='o', segment='s', p_low=0.02, p_high=0.05, out_dir=tmp_path / 'other', purpose='proof')


@pytest.mark.parametrize('interpretation,to', [('pass', None), ('stop', 'supported'), ('stop', 'refuted')])
def test_learning_card_cannot_pass_support_or_refute(business, interpretation, to):
    plan(business, purpose='learning')
    approve(business)
    updates = [{'assumption_id': 'A-pay', 'to': to, 'reason': 'x'}] if to else []
    with pytest.raises(ValueError, match='learning test'):
        c.experiment_close(business, 'a', 'E-one', result(9, 9, interpretation, updates), 'close-1', 'close')
    assert c.experiment_card(business, 'a', 'E-one')['status'] == 'approved'
    assert c.assumption_register(business, 'a')['entries'][0]['status'] == 'unknown'


def test_case_insights_label_a_closed_learning_test():
    card = draft(purpose='learning', status='closed', result=result(1, 0, 'repeat', []))
    plain = draft(exp_id='E-two', status='closed', result=result(1, 0, 'repeat', []))
    text = register_blocks(f'# X\n\n## {CHANGE_TRIGGER}\n', {}, [card, plain])
    assert '- E-one (learning test, repeat): ' in text and '- E-two (repeat): ' in text


def test_card_without_purpose_keeps_its_earlier_digest():
    assert c.frozen_digest(draft()) == '29e0491170178f7ac902389ccac52ec6ed17d81462d1e7a50422cbb3422badd9'
    assert c.frozen_digest(draft(purpose='learning')) != c.frozen_digest(draft())


def test_library_has_the_responder_interview():
    library = load_library(REPO)
    assert validate_library(library) == []
    entry = next(x for x in library['experiments'] if x['id'] == 'responder-interview')
    assert entry['assumption_types'] == ['desirability'] and entry['evidence_strength'] == 'directional'
    assert entry['authorization_needed'] == 'outreach' and entry['reference'] == 'references/smoke-test.md'
    assert entry['kit_script'] == 'scripts/evidence_scout/build_interview_kit.py'
    assert any('incentive' in rule for rule in entry['disclosure_rules'])


# ---- the whole chain ----

def cli(script, *args):
    done = subprocess.run([sys.executable, str(REPO / 'scripts' / script), *map(str, args)], cwd=REPO,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_kit_to_responder_interviews(business, tmp_path):
    run = business / 'cases/a/market_research/pain_points/runs/source'
    run.mkdir(parents=True)
    (run / 'summary.json').write_text(json.dumps({'topic': 'bookkeeping delays', 'customer_segment': 'solo owners'}))
    out = run / 'experiments/smoke'
    cli('evidence_scout/build_smoke_test_kit.py', '--run-dir', run, '--experiment-id', 'E-chain', '--assumption-id', 'A-pay',
        '--offer', 'Books in 48 hours', '--segment', 'solo owners', '--purpose', 'learning', '--out-dir', out)
    case = ('--workspace', business, '--case', 'a')
    cli('case_workspace.py', 'experiment-plan', *case, '--input', out / 'experiment-card.json',
        '--decision-id', 'plan-chain', '--reason', 'plan')
    budget = json.loads((out / NEW_NAME).read_text())
    budget.update(status='approved', approved_by='founder', approved_at='2026-12-27', requested_amount=50, currency='EUR')
    (out / NEW_NAME).write_text(json.dumps(budget))
    for action in ('approve', 'start'):
        cli('case_workspace.py', f'experiment-{action}', *case, '--experiment', 'E-chain',
            '--decision-id', f'{action}-chain', '--reason', action)
    assert page()['experiment_card'] == 'E-chain'

    export = tmp_path / 'signups.csv'
    with export.open('w', newline='') as fh:
        writer = csv.DictWriter(fh, fieldnames=['email', 'name', 'variant', 'channel', 'stage'])
        writer.writeheader()
        writer.writerow({'email': 'booked@example.com', 'name': 'Testperson Booked', 'variant': 'V1', 'channel': 'ads', 'stage': 'booked'})
        writer.writerow({'email': 'signup@example.com', 'name': 'Testperson Signup', 'variant': 'V1', 'channel': 'ads', 'stage': 'signed_up'})
    outcome, ledger = tmp_path / 'result.json', out / 'responders.json'
    cli('evidence_scout/import_responders.py', '--card', business / 'cases/a/experiments/E-chain.json', '--source', export,
        '--preset', 'generic_csv', '--out', outcome)
    outcome.write_text(json.dumps({**json.loads(outcome.read_text()), 'interpretation': 'repeat'}))
    cli('case_workspace.py', 'experiment-close', *case, '--experiment', 'E-chain', '--input', outcome,
        '--decision-id', 'close-chain', '--reason', 'Recruited two people.')
    card = c.experiment_card(business, 'a', 'E-chain')
    assert card['status'] == 'closed' and card['result']['counts']['V1']['ads']['booked'] == 1

    cli('evidence_scout/build_interview_kit.py', '--run-dir', run, '--responders', ledger, '--allow-empty-evidence')
    tracker = next(run.glob('interview*/interview-tracker.md')).read_text()
    booked = next(r for r in json.loads(ledger.read_text()) if r['stage'] == 'booked')
    assert f"| {booked['id']} | V1 | ads | unresolved | unresolved |" in tracker
    for text in (tracker, ledger.read_text(), json.dumps(card)):
        assert 'example.com' not in text and 'Testperson' not in text
