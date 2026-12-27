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

from scripts import case_status
from scripts import case_workspace as c
from scripts import project_repo
from scripts import route_workflow as routing
from scripts.evidence_scout import build_smoke_test_kit as kit
from scripts.evidence_scout import workspace
from scripts.validate_case_artifacts import load_library, validate_card, validate_library
from scripts.validate_case_insights import CHANGE_TRIGGER, register_blocks
from test_experiment_cards import draft, result
import route_parity

REPO = Path(__file__).resolve().parents[1]
LEARNING = 'Learning test: recruits people to interview. It cannot pass or fail demand.'
PAGE = dict(project='topic', intent='validation-page', task_scope='execution',
            check_skill='brand-website-designer-builder')
APPROVED = {'status': 'approved', 'approved_by': 'founder', 'approved_at': '2026-12-27', 'requested_amount': 50, 'currency': 'EUR'}
NEEDS_NEW_FILE = r'budget\.approval\.json with status approved, approved_by, approved_at and requested_amount'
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


@pytest.fixture
def git_identity(tmp_path, monkeypatch):
    config = tmp_path / 'config-repo'
    config.mkdir()
    for args in (['init', '-q'], ['config', 'strategist.projectName', 'Test Person'],
                 ['config', 'strategist.projectEmail', 'test@example.com']):
        subprocess.run(['git', '-C', str(config), *args], check=True)
    monkeypatch.setenv('GIT_CONFIG_GLOBAL', '/dev/null')
    monkeypatch.setenv('GIT_CONFIG_NOSYSTEM', '1')
    monkeypatch.setenv('STRATEGIST_CONFIG_REPO', str(config))


def budget_ref(root, name=NEW_NAME):
    relative = f'cases/a/market_research/smoke/{name}'
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(APPROVED))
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
    assert f'`projects/topic/business-analysis/cases/a/market_research/smoke/{NEW_NAME}`' in blocked()
    assert (routing.ROOT / f'projects/topic/business-analysis/cases/a/market_research/smoke/{NEW_NAME}').is_file()
    argv = shlex.split(offered[0])[2:]
    argv[argv.index('--workspace') + 1] = str(business)
    assert c.main(argv) == 0
    assert page()['experiment_card'] == 'E-one'


@pytest.mark.parametrize('refs', [[], ['x'], [{}], [{'path': '/etc/budget.approval.json'}], None])
def test_planned_card_with_a_broken_budget_reference_still_answers(business, refs):
    plan(business)
    edit_card(business, lambda card: card.update(authorization_refs=refs))
    assert 'case is not selected' in blocked() and 'approves the budget file of the planned card' in blocked()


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
    assert 'card E-one covers only this test page' in packet['reason']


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


@pytest.mark.parametrize('content', ['{', '[]', '{}'])
def test_unreadable_card_is_named_and_does_not_hide_others(business, content):
    bad = business / 'cases/a/experiments/E-bad.json'
    bad.parent.mkdir(exist_ok=True)
    bad.write_text(content)
    message = blocked()
    assert 'case is not selected' in message and 'E-bad.json' in message
    bad.unlink()
    plan(business)
    approve(business)
    bad.write_text(content)
    packet = page()
    assert packet['experiment_card'] == 'E-one' and 'E-bad.json' in packet['reason']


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
    for intent, skill, scope, hint in (('gtm-strategy', 'positioning-gtm', 'strategy', False),
                                       ('website-build', 'brand-website-designer-builder', 'execution', True)):
        with pytest.raises(ValueError, match='case is not selected') as caught:
            routing.route_request('Go', project='topic', case_id='a', intent=intent, task_scope=scope, check_skill=skill)
        assert ('opens only the test page' in str(caught.value)) is hint


def website(case_id='a', request='Build a landing page for the smoke test'):
    """The message of a request without an intent, which the router reads as a full website."""
    with pytest.raises(ValueError, match='case is not selected') as caught:
        routing.route_request(request, project='topic', case_id=case_id)
    return str(caught.value)


def test_landing_page_request_without_an_intent_names_the_smoke_test_way_in(business):
    assert 'smoke' not in website().lower()  # no card yet: the ordinary refusal
    plan(business)
    argv = shlex.split(next(x for x in commands(website()) if 'experiment-approve' in x))[2:]
    argv[argv.index('--workspace') + 1] = str(business)
    assert c.main(argv) == 0
    assert follow_route(website(), 'validation-page')['experiment_card'] == 'E-one'
    c.add_case(business, 'b', 'B')
    assert 'smoke' not in website('b').lower()


def test_landing_page_for_a_selected_case_also_names_the_way_in(business):
    plan(business)
    approve(business)
    c.select(business, 'a', 'One scope', 'choose-a', 'Founder chose A.')
    packet = routing.route_request('Build a landing page for the smoke test', project='topic', case_id='a')
    assert packet['route_id'] == 'website-build' and packet['gate_blocked'] is True and 'experiment_card' not in packet
    assert follow_route(packet['reason'], 'validation-page')['experiment_card'] == 'E-one'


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
    (lambda card: card.update(authorization_refs=['x']), 'is malformed'),
    (lambda card: card['authorization_refs'][0].update(path='../budget.approval.json'), 'case-local'),
    (lambda card: card['authorization_refs'].append({'path': 'cases/a/budget.approval.json', 'digest': 'a' * 64}), 'is missing'),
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


@pytest.mark.parametrize('approval', [{'status': 'approved'}, APPROVED], ids=['bare', 'complete'])
def test_old_approval_name_is_refused_when_approving_and_routing(business, approval):
    plan(business)
    ref = budget_ref(business, OLD_NAME)
    approval_file(business, OLD_NAME).write_text(json.dumps(approval))
    ref['digest'] = c.digest(approval_file(business, OLD_NAME).read_bytes())
    edit_card(business, lambda card: card.update(authorization_refs=[ref]))
    with pytest.raises(ValueError, match=NEEDS_NEW_FILE):
        approve(business)
    with pytest.raises(ValueError, match='the card still points to .*budget-approval.json: plan a new card with `supersedes`'):
        approve(business)
    edit_card(business, lambda card: card.update(status='approved'))
    refused('not a budget approval file')
    assert re.search(NEEDS_NEW_FILE, blocked())
    assert 'the card still points to' in blocked() and 'plan a new card with `supersedes`' in blocked()
    c.experiment_plan(business, 'a', draft('E-two', 'message-smoke-test', authorization_refs=[budget_ref(business)],
                                           supersedes='E-one'), 'plan-2', 'new file')  # what the message says works
    c.experiment_transition(business, 'a', 'E-two', 'approve', 'approve-2', 'approve')
    assert page()['experiment_card'] == 'E-two'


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


@pytest.mark.parametrize('change,reason', [
    ({'approved_by': None}, 'approved_by'), ({'approved_by': '  '}, 'approved_by'), ({'approved_at': None}, 'approved_at'),
    *[({'requested_amount': value}, 'requested_amount') for value in (None, -1, '50', True, float('nan'), float('inf'))],
])
def test_each_approval_field_is_required(business, change, reason):
    plan(business)
    set_status(approval_file(business), 'approved', **change)
    with pytest.raises(ValueError, match=reason):
        approve(business)
    assert c.experiment_card(business, 'a', 'E-one')['status'] == 'planned'
    digest = c.digest(approval_file(business).read_bytes())
    edit_card(business, lambda card: (card.update(status='approved'), card['authorization_refs'][0].update(digest=digest)))
    refused(reason)


def test_all_missing_approval_fields_are_named(business):
    plan(business)
    approval_file(business).write_text('{"status": "approved"}')
    with pytest.raises(ValueError, match='approved_by, approved_at, requested_amount'):
        approve(business)


def test_free_channel_can_be_approved(business):
    plan(business)
    set_status(approval_file(business), 'approved', requested_amount=0, currency=None)
    approve(business)
    assert page()['experiment_card'] == 'E-one'


def test_another_card_is_no_budget_approval(business):
    c.experiment_plan(business, 'a', draft('E-econ', 'unit-economics-run'), 'plan-econ', 'plan')
    c.experiment_transition(business, 'a', 'E-econ', 'approve', 'approve-econ', 'approve')
    path = 'cases/a/experiments/E-econ.json'
    ref = {'path': path, 'digest': c.digest((business / path).read_bytes())}
    with pytest.raises(ValueError, match='budget.approval.json'):
        c.experiment_plan(business, 'a', draft(library_id='message-smoke-test', authorization_refs=[ref]), 'plan-1', 'plan')
    plan(business)
    edit_card(business, lambda card: card.update(authorization_refs=[ref]))
    with pytest.raises(ValueError, match='not a budget approval file'):
        approve(business)
    edit_card(business, lambda card: card.update(status='approved'))
    refused('not a budget approval file')


@pytest.mark.parametrize('library_id', ['message-smoke-test', 'priced-fake-door'])
def test_new_card_cannot_use_the_old_approval_name(business, library_id):
    with pytest.raises(ValueError, match=NEEDS_NEW_FILE) as caught:
        plan(business, library_id, name=OLD_NAME)
    assert 'still points' not in str(caught.value)  # no card exists yet
    assert c.experiment_cards(business, 'a') == []


def test_other_experiment_types_keep_their_authorization_rule(business):
    path = business / 'cases/a/market_research/outreach.json'
    path.write_text('{"status": "approved"}')
    ref = {'path': 'cases/a/market_research/outreach.json', 'digest': 'a' * 64}
    c.experiment_plan(business, 'a', draft(library_id='feasibility-check', authorization_refs=[ref]), 'plan-1', 'plan')
    assert approve(business)['status'] == 'approved'
    edit_card(business, lambda card: card.update(library_id='message-smoke-test'))
    refused('not a budget approval file')


@pytest.mark.parametrize('purpose', ['E-one: do owners book a call?', None])
def test_approve_prints_who_when_how_much_and_what_for(business, capsys, purpose):
    plan(business)
    set_status(approval_file(business), 'approved', decision_informed=purpose)
    assert c.main(['experiment-approve', '--workspace', str(business), '--case', 'a', '--experiment', 'E-one',
                   '--decision-id', 'approve-1', '--reason', 'ok']) == 0
    assert capsys.readouterr().out.startswith('approved\nBudget approved by founder on 2026-12-27: 50 EUR, for: '
                                              f"{purpose or '(not recorded)'}\n")


# ---- learning tests ----

def closed_learning_card(root):
    """Reference to a closed learning card with nine bookings."""
    ledger = root / 'cases/a/market_research/smoke/responders.json'
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text('[{"id": "R-1", "stage": "booked"}]')
    plan(root, purpose='learning', responders_ref=file_ref(root, 'cases/a/market_research/smoke/responders.json'))
    approve(root)
    c.experiment_close(root, 'a', 'E-one', result(5, 4, 'repeat', []), 'close-1', 'close')
    return {**file_ref(root, 'cases/a/experiments/E-one.json'), 'id': 'E-one'}


def file_ref(root, path):
    return {'path': path, 'digest': c.digest((root / path).read_bytes())}


def interview(root, number=1):
    path = f'cases/a/market_research/interview-{number}.json'
    (root / path).write_text(json.dumps([{'id': f'IV-{number}'}]))
    return {**file_ref(root, path), 'id': f'IV-{number}'}


def set_assumption(root, status, evidence=(), counter=(), decision='assume-1'):
    current = c.assumption_register(root, 'a')
    entry = {k: current['entries'][0][k] for k in c.AUTHORED_ENTRY_FIELDS}
    entry.update(status=status, evidence_refs=list(evidence), counter_evidence_refs=list(counter), confidence_note='Checked.')
    return c.publish_assumptions(root, 'a', {'revision': current['revision'], 'owner_module': 'opportunity-risk-designer',
                                             'entries': [entry]}, decision, 'update')


@pytest.mark.parametrize('status,sides', [
    ('supported', ('L', '')), ('refuted', ('', 'L')), ('refuted', ('L', '')), ('refuted', ('I', 'L')),
    ('contested', ('I', 'L')), ('contested', ('L', 'I')), ('contested', ('L', 'L')), ('supported', ('L', 'I')),
])
def test_register_refuses_a_status_decided_by_a_learning_test(business, status, sides):
    refs = {'L': [closed_learning_card(business)], 'I': [interview(business)], '': []}
    with pytest.raises(ValueError, match='people to interview'):
        set_assumption(business, status, refs[sides[0]], refs[sides[1]])
    assert c.case_manifest(business, 'a')['decision_kpis']['critical_tested'] == 0
    assert '| A | 0 of 1 |' in (business / 'README.md').read_text()


def test_responder_list_of_a_learning_test_decides_nothing(business):
    closed_learning_card(business)
    ref = {**file_ref(business, 'cases/a/market_research/smoke/responders.json'), 'id': 'R-1'}
    with pytest.raises(ValueError, match='people to interview'):
        set_assumption(business, 'supported', [ref])


@pytest.mark.parametrize('status', ['supported', 'refuted', 'contested', 'unknown'])
def test_learning_test_may_be_cited_next_to_deciding_evidence(business, status):
    card, one, two = closed_learning_card(business), interview(business), interview(business, 2)
    evidence = [card, one] if status in {'supported', 'contested'} else [card]
    counter = [card, two] if status in {'refuted', 'contested'} else []
    assert set_assumption(business, status, evidence, counter)['entries'][0]['status'] == status
    assert c.case_manifest(business, 'a')['decision_kpis']['critical_tested'] == (status != 'unknown')


@pytest.mark.parametrize('source', ['card', 'responder list'])
@pytest.mark.parametrize('change', [lambda card: card.pop('purpose'), lambda card: card.update(purpose='decision'),
                                    lambda card: card.pop('variants')], ids=['purpose removed', 'purpose changed', 'field removed'])
def test_register_refuses_a_card_changed_after_it_was_frozen(business, change, source):
    closed_learning_card(business)
    edit_card(business, change)
    path, name = (('cases/a/experiments/E-one.json', 'E-one') if source == 'card'
                  else ('cases/a/market_research/smoke/responders.json', 'R-1'))
    ref = {**file_ref(business, path), 'id': name}
    for number, status in enumerate(('supported', 'unknown')):  # as context too
        with pytest.raises(ValueError, match='E-one changed after it was frozen'):
            set_assumption(business, status, [interview(business), ref], decision=f'assume-{number}')


def test_card_without_a_stored_digest_can_still_be_cited(business):
    path = 'cases/a/market_research/card.json'
    (business / path).write_text(json.dumps(draft(kill_rule='Edited by hand.')))
    assert set_assumption(business, 'supported', [{**file_ref(business, path), 'id': 'E-one'}])['entries'][0]['status'] == 'supported'


def test_card_without_purpose_still_updates_and_supports(business):
    plan(business)
    approve(business)
    c.experiment_close(business, 'a', 'E-one', result(5, 5), 'close-1', 'close')
    entry = c.assumption_register(business, 'a')['entries'][0]
    assert entry['status'] == 'supported' and c.case_manifest(business, 'a')['decision_kpis']['critical_tested'] == 1
    set_assumption(business, 'supported', entry['evidence_refs'])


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


@pytest.mark.parametrize('interpretation,to', [('pass', None), ('stop', 'supported'), ('stop', 'refuted'),
                                               ('stop', 'contested'), ('stop', 'unknown')])
def test_learning_card_cannot_pass_or_change_an_assumption(business, interpretation, to):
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
    assert '- E-one (learning test, repeat; 200 responded (clicks and signups), 1 booked): ' in text and '- E-two (repeat): ' in text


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


# ---- routes without an approved card ----

@pytest.mark.parametrize('planned', [False, True])
def test_routes_without_an_approved_card_match_the_earlier_router(tmp_path, monkeypatch, planned):
    """The snapshot was written by the router at be66ff2 with route_parity.outcomes; only appended hints may differ."""
    monkeypatch.setattr(routing, 'ROOT', tmp_path)
    monkeypatch.setattr(workspace, 'ROOT', tmp_path)
    route_parity.workspace(tmp_path)
    if planned:
        root = tmp_path / 'projects/topic/business-analysis'
        for case_id in ('a', 'b'):
            c.publish_assumptions(root, case_id, {'revision': 1, 'owner_module': 'idea-grill', 'entries': [{
                'id': 'A-pay', 'statement': 'Owners pay.', 'type': 'desirability', 'importance': 'critical', 'status': 'unknown',
                'evidence_refs': [], 'counter_evidence_refs': [], 'confidence_note': 'Not checked.'}]}, 'seed-' + case_id, 'seed')
            c.experiment_plan(root, case_id, draft(library_id='message-smoke-test'), 'plan-' + case_id, 'plan')
    expected = json.loads((REPO / 'tests/fixtures/route-parity-be66ff2.json').read_text())
    assert route_parity.outcomes(tmp_path) == expected


# ---- the whole chain ----

def cli(script, *args):
    done = subprocess.run([sys.executable, str(REPO / 'scripts' / script), *map(str, args)], cwd=REPO,
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_kit_to_responder_interviews(business, tmp_path, git_identity):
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
        writer.writerow({'email': 'click@example.com', 'name': 'Testperson Click', 'variant': 'V1', 'channel': 'ads', 'stage': 'clicked'})
    outcome, ledger = tmp_path / 'result.json', out / 'responders.json'
    # An export put inside the project is refused and, saved before anyone notices, still never reaches the repository.
    project = tmp_path / 'projects/topic'
    inside = out / 'signups.csv'
    inside.write_text(export.read_text())
    before = ledger.read_text()
    args = ['--card', business / 'cases/a/experiments/E-chain.json', '--preset', 'generic_csv', '--out', outcome, '--source']
    done = subprocess.run([sys.executable, str(REPO / 'scripts/evidence_scout/import_responders.py'), *map(str, args), str(inside)],
                          cwd=REPO, capture_output=True, text=True)
    assert done.returncode == 2 and 'outside projects/' in done.stderr
    assert ledger.read_text() == before and not outcome.exists() and not (out / 'responders.salt').exists()
    project_repo.init_repo(project)
    cli('evidence_scout/import_responders.py', *args, export)
    project_repo.save(project, 'after import')
    assert not subprocess.run(['git', '-C', str(project), 'grep', '-lE', 'example\\.com|Testperson', 'HEAD'],
                              capture_output=True, text=True).stdout
    outcome.write_text(json.dumps({**json.loads(outcome.read_text()), 'interpretation': 'repeat'}))
    cli('case_workspace.py', 'experiment-close', *case, '--experiment', 'E-chain', '--input', outcome,
        '--decision-id', 'close-chain', '--reason', 'Recruited two people.')
    card = c.experiment_card(business, 'a', 'E-chain')
    assert card['status'] == 'closed' and card['result']['counts']['V1']['ads']['booked'] == 1

    cli('evidence_scout/build_interview_kit.py', '--run-dir', run, '--responders', ledger, '--allow-empty-evidence')
    tracker = next(run.glob('interview*/interview-tracker.md')).read_text()
    booked = next(r for r in json.loads(ledger.read_text()) if r['stage'] == 'booked')
    assert f"| {booked['id']} | V1 | ads | unresolved | unresolved |  |  |  | booked |" in tracker
    assert '| V1 | ads | unresolved | unresolved |  |  |  | responded |' in tracker
    assert '| V1 | ads | unresolved | unresolved |  |  |  | clicked |' in tracker
    note = next(r for r in case_status.case_status(business, 'a') if r['route_id'] == 'interview-bridge')['notes']
    assert '3 clicked, 2 signed up, 1 booked' in note and 'left contact details' in note
    assert 'E-chain (learning test, repeat; 3 clicked, 2 signed up, 1 booked)' in register_blocks(
        f'# X\n\n## {CHANGE_TRIGGER}\n', {}, [card])
    assert 'left contact details' in tracker and 'to interview' not in note
    assert 'raw export' in (out / 'smoke-test-plan.md').read_text() and 'identities stay' not in (out / 'smoke-test-plan.md').read_text()
    for text in (tracker, ledger.read_text(), json.dumps(card)):
        assert 'example.com' not in text and 'Testperson' not in text


def test_running_card_with_the_old_approval_name_needs_a_new_card_without_supersedes(business):
    plan(business)
    approve(business)
    c.experiment_transition(business, 'a', 'E-one', 'start', 'start-1', 'start')
    edit_card(business, lambda card: card.update(authorization_refs=[budget_ref(business, OLD_NAME)]))
    assert '(without `supersedes` if this card is already running)' in blocked()
    new = dict(library_id='message-smoke-test', authorization_refs=[budget_ref(business)])
    with pytest.raises(ValueError, match='only planned or approved'):
        c.experiment_plan(business, 'a', draft('E-two', supersedes='E-one', **new), 'plan-2', 'new file')
    c.experiment_plan(business, 'a', draft('E-two', **new), 'plan-2', 'new file')
    c.experiment_transition(business, 'a', 'E-two', 'approve', 'approve-2', 'approve')
    assert page()['experiment_card'] == 'E-two'
