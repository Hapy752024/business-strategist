"""Per-case sparring log: founder predictions, gate arguments and commitments.

The log lives at cases/<case_id>/sparring-log.json under the business root. Entries
are only ever added to or completed, never edited or deleted. It is not a case
publication, so writes use the project lock and an atomic replace, not `publish`.
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jsonschema import Draft202012Validator

from scripts import case_workspace as cases

SCHEMA = json.loads((cases.ROOT / 'schemas/sparring-log.schema.json').read_text())
LOG = 'sparring-log.json'
METHODS = {'smoke_test', 'responder_interview', 'other_interview', 'other'}
DECISIONS = {'continue', 'change', 'stop'}
OUTCOMES = {'done', 'not_done', 'dropped'}
# A URL ends where the text goes on as part of the same address.
URL_END = r'(?![\w\-~%/?#&=+@]|\.\w|:\d)'


def _text(name, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be non-empty')
    return value.strip()


def _empty(case_id):
    return {'schema_version': 1, 'case_id': case_id, 'rounds': [], 'commitments': []}


def _path(root, case_id):
    return cases.safe(root, str((cases.resolve(root, case_id) / LOG).relative_to(Path(root).absolute())))


def read_log(root, case_id):
    root = Path(root).absolute()
    path = _path(root, case_id)
    if not path.exists():
        return _empty(case_id)
    try:
        log = json.loads(path.read_text())
        if (not isinstance(log, dict) or log.get('case_id') != case_id
                or any(Draft202012Validator(SCHEMA).iter_errors(log))):
            raise ValueError
    except (ValueError, OSError):
        raise ValueError(f'unreadable sparring log: {path}') from None
    return log


def _update(root, case_id, change):
    root = Path(root).absolute()
    with cases.project_lock(root):
        log = read_log(root, case_id)
        record = change(log)
        errors = [e.message for e in Draft202012Validator(SCHEMA).iter_errors(log)]
        if errors:
            raise ValueError('sparring log entry is invalid: ' + errors[0])
        cases.atomic(_path(root, case_id), cases.encoded(log))
        return record


def _find(items, item_id, what):
    for item in items:
        if item['id'] == item_id:
            return item
    raise ValueError(f'unknown {what}: {item_id}')


def open_round(root, case_id, *, kind, question, position, prediction=None, confidence=None, stop_condition=None):
    if kind not in {'prediction', 'gate'}:
        raise ValueError('kind must be prediction or gate')
    record = {'kind': kind, 'status': 'open', 'question': _text('question', question),
              'position': _text('position', position), 'declined': False}
    if kind == 'prediction':
        if prediction is None and confidence is None:
            record.update(prediction=None, confidence=None, declined=True)
        else:
            if prediction is None or confidence is None:
                raise ValueError('a prediction needs both prediction and confidence, or neither')
            if type(confidence) is not int or not 0 <= confidence <= 100:
                raise ValueError('confidence must be an integer from 0 to 100')
            record.update(prediction=_text('prediction', prediction), confidence=confidence)
    else:
        if prediction is not None or confidence is not None:
            raise ValueError('a gate round takes no prediction or confidence')
    if kind == 'gate' or stop_condition is not None:
        record['stop_condition'] = _text('stop_condition', stop_condition)

    def change(log):
        record.update(id=f'R-{len(log["rounds"]) + 1:03d}', opened_at=cases.now())
        log['rounds'].append(record)
        return record
    return _update(root, case_id, change)


def _source(root, case_id, relative):
    relative = _text('source', relative)
    bad = ValueError(f'source not usable: {relative}')
    try:
        path = cases.safe(root, relative)
    except ValueError:
        raise bad from None
    parts = Path(relative).parts
    if not (parts[0] == 'market_research' or parts[:2] == ('cases', case_id)):
        raise ValueError(f'source outside market_research/ and cases/{case_id}/: {relative}')
    if path == _path(root, case_id):
        raise ValueError(f'source must not be the sparring log: {relative}')
    if not path.is_file():
        raise bad
    data = path.read_bytes()
    if not data.strip(b'\0'):
        raise ValueError(f'source is empty: {relative}')
    return Path(relative).as_posix(), data.decode('utf-8', 'replace').replace('\\/', '/')


def reveal(root, case_id, round_id, *, result, sources=(), urls=(), coverage_gap=''):
    root = Path(root).absolute()
    result = _text('result', result)
    coverage_gap = (coverage_gap or '').strip()
    urls = [_text('url', u) for u in urls]
    texts = dict(_source(root, case_id, s) for s in sources)
    if not texts and not coverage_gap:
        raise ValueError('reveal needs a source file, or a coverage_gap naming what was searched and what failed')
    if urls and not texts:
        raise ValueError('urls need a source file that contains them')
    for url in urls:
        pattern = re.compile(re.escape(url) + URL_END)
        if not any(pattern.search(t) for t in texts.values()):
            raise ValueError(f'URL not found in any source: {url}')

    def change(log):
        r = _find(log['rounds'], round_id, 'round')
        if r['status'] != 'open':
            raise ValueError(f'round {round_id} is not open (status: {r["status"]})')
        r.update(status='revealed', result=result, sources=list(texts), urls=list(dict.fromkeys(urls)),
                 coverage_gap=coverage_gap, revealed_at=cases.now())
        return r
    return _update(root, case_id, change)


def decline_gate(root, case_id, *, reason):
    reason = _text('reason', reason)

    def change(log):
        now = cases.now()
        r = {'id': f'R-{len(log["rounds"]) + 1:03d}', 'kind': 'gate', 'status': 'closed', 'declined': True,
             'question': 'Founder declined to argue the case for continuing.', 'position': reason,
             'reason': reason, 'opened_at': now, 'closed_at': now}
        log['rounds'].append(r)
        return r
    return _update(root, case_id, change)


def close_round(root, case_id, round_id, *, decision, reason):
    if decision not in DECISIONS:
        raise ValueError('decision must be continue, change or stop')
    reason = _text('reason', reason)

    def change(log):
        r = _find(log['rounds'], round_id, 'round')
        if r['status'] != 'revealed':
            raise ValueError(f'round {round_id} must be revealed before closing (status: {r["status"]})')
        r.update(status='closed', decision=decision, reason=reason, closed_at=cases.now())
        return r
    return _update(root, case_id, change)


def commit_to(root, case_id, *, action, due, stop_if, method='other', why_not_smoke_test=''):
    action, stop_if = _text('action', action), _text('stop_if', stop_if)
    try:
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', due or ''):
            raise ValueError
        datetime.date.fromisoformat(due)
    except ValueError:
        raise ValueError('due must be a real date as YYYY-MM-DD') from None
    if method not in METHODS:
        raise ValueError('method must be smoke_test, responder_interview, other_interview or other')
    why = (why_not_smoke_test or '').strip()
    if method == 'other_interview' and not why:
        raise ValueError('interviewing people you know needs why_not_smoke_test; the smoke test is the default')

    def change(log):
        r = {'id': f'C-{len(log["commitments"]) + 1:03d}', 'action': action, 'due': due, 'stop_if': stop_if,
             'method': method, 'why_not_smoke_test': why, 'status': 'open', 'created_at': cases.now()}
        log['commitments'].append(r)
        return r
    return _update(root, case_id, change)


def resolve_commitment(root, case_id, commitment_id, *, outcome, observed):
    if outcome not in OUTCOMES:
        raise ValueError('outcome must be done, not_done or dropped')
    observed = _text('observed', observed)

    def change(log):
        r = _find(log['commitments'], commitment_id, 'commitment')
        if r['status'] != 'open':
            raise ValueError(f'commitment {commitment_id} is not open')
        r.update(status='resolved', outcome=outcome, observed=observed, resolved_at=cases.now())
        return r
    return _update(root, case_id, change)


def gate_ready(root, case_id, round_id):
    r = _find(read_log(root, case_id)['rounds'], round_id, 'round')
    if r['kind'] != 'gate':
        raise ValueError(f'round {round_id} is not a gate round')
    if r['declined']:
        return r
    if r['status'] != 'closed':
        raise ValueError(f'gate {round_id} is not closed (status: {r["status"]})')
    if r['decision'] == 'stop':
        raise ValueError(f'gate {round_id} ended in stop')
    if not r['sources']:
        raise ValueError(f'gate {round_id} has no source: a counter-argument from a coverage gap does not pass')
    return r


LINES = {
    'predict': 'Show the founder these recorded words. Reveal the result only in your next reply.',
    'declined': 'Reveal the result and its meaning. No comparison is possible; do not press.',
    'gate': 'Search the web for the strongest evidence against continuing, save it, then run reveal with those files.',
    'reveal': 'Say: "You predicted X at Y%; the result is Z." Name the gap, then its meaning.',
    'decide': 'Ask the founder to decide: continue, change or stop. Do not decide for them.',
    'record': 'Show the founder these recorded words and correct them if they object.',
}


def _line(action, record):
    if action in {'open', 'reveal'}:
        if record['kind'] == 'gate':
            return LINES['gate' if action == 'open' else 'decide']
        if record['declined']:
            return LINES['declined']
        return LINES['predict' if action == 'open' else 'reveal']
    return LINES['record']


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['open', 'reveal', 'close', 'decline-gate', 'commit', 'resolve', 'show'])
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--case', required=True)
    for flag in ('kind', 'question', 'position', 'prediction', 'stop-condition', 'round', 'result', 'coverage-gap',
                 'decision', 'reason', 'action', 'due', 'stop-if', 'method', 'why-not-smoke-test',
                 'commitment', 'outcome', 'observed'):
        parser.add_argument('--' + flag, default=None)
    parser.add_argument('--confidence', type=int, default=None)
    parser.add_argument('--source', action='append', default=[])
    parser.add_argument('--url', action='append', default=[])
    args = parser.parse_args(argv)
    try:
        ws = args.workspace
        if (ws / cases.PROJECT).exists() and cases.load(ws / cases.PROJECT).get('controller_kind') == 'umbrella':
            ws = cases.safe(ws, cases.read_project(ws)['subprojects']['business']['path'])
        a, case = args.command, args.case
        if a == 'show':
            print(cases.encoded(read_log(ws, case)), end='')
            return 0
        if a == 'open':
            record = open_round(ws, case, kind=args.kind, question=args.question, position=args.position,
                                prediction=args.prediction, confidence=args.confidence, stop_condition=args.stop_condition)
        elif a == 'reveal':
            record = reveal(ws, case, args.round, result=args.result, sources=args.source, urls=args.url,
                            coverage_gap=args.coverage_gap or '')
        elif a == 'close':
            record = close_round(ws, case, args.round, decision=args.decision, reason=args.reason)
        elif a == 'decline-gate':
            record = decline_gate(ws, case, reason=args.reason)
        elif a == 'commit':
            record = commit_to(ws, case, action=args.action, due=args.due, stop_if=args.stop_if,
                               method=args.method or 'other', why_not_smoke_test=args.why_not_smoke_test or '')
        else:
            record = resolve_commitment(ws, case, args.commitment, outcome=args.outcome, observed=args.observed)
        print(cases.encoded(record) + _line(a, record))
        return 0
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, ' '.join(str(exc).split()) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
