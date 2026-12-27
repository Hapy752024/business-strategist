"""Per-case sparring log: founder predictions, gate arguments and commitments.

The log lives at cases/<case_id>/sparring-log.json under the business root. Entries
are only ever added to or completed, never edited or deleted. It is not a case
publication, so writes use the project lock and an atomic replace, not `publish`.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import html
import html.entities
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jsonschema import Draft202012Validator

from scripts import case_workspace as cases

SCHEMA = json.loads((cases.ROOT / 'schemas/sparring-log.schema.json').read_text())
LOG = 'sparring-log.json'
METHODS = {'smoke_test', 'responder_interview', 'other_interview', 'other'}
DECISIONS = {'continue', 'change', 'stop'}
OUTCOMES = {'done', 'not_done', 'dropped'}
# Files the toolkit generates are not retrieved evidence, wherever they lie.
GENERATED = {'manifest.json', 'experiment-card.json', 'message-variants.json', 'budget-approval.json',
             'budget.approval.json', 'smoke-test-plan.md'}
ACCEPTED = ('accepted sources: files under market_research/, files under cases/<case>/market_research/ '
            '(not manifest.json or smoke-kit templates), and closed experiment cards with a result '
            '(cases/<case>/experiments/E-*.json)')
JSON_DEPTH = 3
ENTITY = re.compile(r'&(#[0-9]+|#[xX][0-9a-fA-F]+|\w+);')
UNICODE_ESCAPES = re.compile(r'(?:\\u[0-9a-fA-F]{4})+')
# Sentence punctuation ends an address only when an end follows it: `it's` and `v1.2` run on.
SENTENCE = re.compile("[.,;:!?'*\u2019\u2013]*")
# An escaped line break, tab or quote; any other backslash (`\\_`, `\\u0026`, `\\x26`) hides more of the address.
ESCAPED_END = re.compile(r'\\+(?:["\snrt]|$)')
# `A...` and `A\u2026` show a shortened address, so they prove nothing about A.
SHORTENED = re.compile('[.,;:!?]*(?:[.]{3}|\u2026)')
TYPOGRAPHIC_ENDS = '\u2014\u2015\u2026\u3002\uff0e\uff61\u3001\uff0c\uff64\uff01\uff1f\uff1b\uff1a\u060c\u061b\u061f\u06d4\u0964'


def _text(name, value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f'{name} must be non-empty')
    return value.strip()


def _empty(case_id):
    return {'schema_version': 1, 'case_id': case_id, 'rounds': [], 'commitments': []}


def _path(root, case_id):
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError('case id must be non-empty')
    return cases.safe(root, str((cases.resolve(root, case_id) / LOG).relative_to(Path(root).absolute())))


def read_log(root, case_id):
    root = Path(root).absolute()
    return load_log(_path(root, case_id), case_id)


def load_log(path, case_id):
    """Read and validate one log file without locks or writes; a missing file is an empty log."""
    path = Path(path)
    if not isinstance(case_id, str) or not case_id.strip():
        raise ValueError('case id must be non-empty')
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
    if kind == 'prediction' and stop_condition is not None:
        raise ValueError('a prediction round takes no stop_condition')
    if kind == 'gate':
        record['stop_condition'] = _text('stop_condition', stop_condition)

    def change(log):
        record.update(id=f'R-{len(log["rounds"]) + 1:03d}', opened_at=cases.now())
        log['rounds'].append(record)
        return record
    return _update(root, case_id, change)


def _json_strings(value, depth=JSON_DEPTH):
    """Decoded string values; strings that hold JSON objects or arrays are decoded too."""
    if isinstance(value, str):
        yield value
        if depth and value.lstrip()[:1] in {'{', '['}:
            try:
                inner = json.loads(value)
            except ValueError:
                return
            yield from _json_strings(inner, depth - 1)
    elif isinstance(value, dict):
        for v in value.values():
            yield from _json_strings(v, depth)
    elif isinstance(value, list):
        for v in value:
            yield from _json_strings(v, depth)


def _parsed(text):
    """JSON (or JSON Lines) document, else None; hopelessly nested text counts as plain text."""
    try:
        try:
            return json.loads(text)
        except ValueError:
            pass
        lines = [x for x in text.splitlines() if x.strip()]
        try:
            return [json.loads(x) for x in lines] if len(lines) > 1 else None
        except ValueError:
            return None
    except RecursionError:
        return None


def _unescape(text):
    """Decode complete HTML entities (ending in a semicolon) only; `&section=` stays as written."""
    def one(m):
        if m.group(1).startswith('#'):
            return html.unescape(m.group(0))
        return html.entities.html5.get(m.group(1) + ';', m.group(0))
    return ENTITY.sub(one, text)


def _plain(text):
    return UNICODE_ESCAPES.sub(lambda m: json.loads(f'"{m.group()}"'), text.replace('\\/', '/'))


def _searchable(text, doc):
    strings = None
    if doc is not None:
        try:
            strings = list(_json_strings(doc))
        except RecursionError:
            pass
    if strings is None:
        strings = [_plain(text)]
    return strings + [d for x in strings if (d := _unescape(x)) != x]


def _ends(c):
    """Characters that never belong to an address: space, quotes, `<>|`, typographic brackets and stops."""
    return (c.isspace() or c in '"<>`|' or c in TYPOGRAPHIC_ENDS
            or (c > '\x7f' and c != '\u2019' and unicodedata.category(c) in {'Pi', 'Pf', 'Ps', 'Pe'}))


def _right_edge_ok(url, text, i):
    """Does the address, ending at text[i], end there rather than run on into a longer one?"""
    if SHORTENED.match(text, i):
        return False
    end = SENTENCE.match(text, i).end()
    if end >= len(text) or _ends(text[end]) or ESCAPED_END.match(text, end):
        return True
    if text[end] in ')]}':
        return url.count('([{'[')]}'.index(text[end])]) <= url.count(text[end])
    return text[i] in ',;' and text.startswith(('http://', 'https://'), i + 1)


def _left_edge_ok(text, start):
    """The address must not start inside another one (a `://` earlier in the same run).

    Linear overall: the scan stops at the `://` of the previous occurrence at the latest.
    """
    for i in range(start - 1, -1, -1):
        c = text[i]
        if _ends(c) or c in "'()[]{},;" or (c == '\\' and text[i + 1] in 'nrt'):
            return True
        if c == ':' and text.startswith('://', i):
            return False
    return True


def _occurs(url, texts):
    """True if the whole address occurs: it does not start inside, or run on into, a longer one."""
    for text in texts:
        start = text.find(url)
        while start != -1:
            if _left_edge_ok(text, start) and _right_edge_ok(url, text, start + len(url)):
                return True
            start = text.find(url, start + 1)
    return False


def _check_url(url):
    parts = urlsplit(url)
    if parts.scheme not in {'http', 'https'} or not parts.hostname or re.search(r'\s', url):
        raise ValueError(f'not a URL (needs http:// or https:// and a host): {url}')


def _from_root(root, written):
    """The path below ``root`` that ``written`` names, read from root, the current folder or any folder above root.

    The first reading that exists wins; the caller applies every source rule to the result."""
    for base in (root, Path.cwd(), *root.parents):
        path = Path(os.path.normpath(base / written))
        if path != root and path.is_relative_to(root) and os.path.lexists(path):
            return path.relative_to(root).as_posix()
    return written


def _source(root, case_id, written):
    written = _text('source', written)
    bad = ValueError(f'source not usable: {written}; paths are relative to {root}; {ACCEPTED}')
    relative = _from_root(root, written)
    try:
        path = cases.safe(root, relative)
    except ValueError:
        raise bad from None
    parts = Path(relative).parts
    experiment = parts[:3] == ('cases', case_id, 'experiments') and len(parts) == 4 and re.fullmatch(r'E-.*\.json', parts[3])
    if not (parts[0] == 'market_research' or parts[:3] == ('cases', case_id, 'market_research') or experiment):
        raise bad
    if path == _path(root, case_id) or parts[-1] in GENERATED or not path.is_file():
        raise bad
    raw = path.read_bytes()
    text = raw.decode('utf-8-sig', 'replace')
    doc = _parsed(text)
    if not text.replace('\0', '').strip() or (doc is None and text.strip() == 'null') or doc in ('', [], {}):
        raise ValueError(f'source is empty: {relative}; {ACCEPTED}')
    if experiment and not (isinstance(doc, dict) and doc.get('status') == 'closed' and doc.get('result') is not None):
        raise ValueError(f'source is an experiment card that is not closed with a result: {relative}; {ACCEPTED}')
    return Path(relative).as_posix(), _searchable(text, doc), hashlib.sha256(raw).hexdigest()


def reveal(root, case_id, round_id, *, result, sources=(), urls=(), coverage_gap=''):
    root = Path(root).absolute()
    result = _text('result', result)
    coverage_gap = (coverage_gap or '').strip()
    urls = [_text('url', u) for u in urls]
    found = {}
    for src in sources:
        name, texts, digest = _source(root, case_id, src)
        found[name] = (texts, digest)
    if not found and not coverage_gap:
        raise ValueError('reveal needs a source file, or a coverage_gap naming what was searched and what failed')
    if urls and not found:
        raise ValueError('urls need a source file that contains them')
    texts = [t for strings, _ in found.values() for t in strings]
    for url in urls:
        _check_url(url)
        if not _occurs(url, texts):
            raise ValueError(f'URL not found as a whole address in any source: {url}')

    def change(log):
        r = _find(log['rounds'], round_id, 'round')
        if r['status'] != 'open':
            raise ValueError(f'round {round_id} is not open (status: {r["status"]})')
        r.update(status='revealed', result=result, sources=list(found),
                 source_digests={k: v[1] for k, v in found.items()}, urls=list(dict.fromkeys(urls)),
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
    latest = [x for x in read_log(root, case_id)['rounds'] if x['kind'] == 'gate'][-1]
    if latest['id'] != round_id:
        raise ValueError(f'gate {round_id} is superseded by newer gate {latest["id"]}')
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
    'predict': 'Show the founder these recorded words, then run reveal with the saved result file.',
    'declined_open': 'Run reveal with the saved result file, or with --coverage-gap if nothing was found.',
    'declined': 'Tell the founder the result and its meaning. No comparison is possible; do not press.',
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
            return LINES['declined_open' if action == 'open' else 'declined']
        return LINES['predict' if action == 'open' else 'reveal']
    return LINES['record']


USED = {
    'open': {'kind', 'question', 'position', 'prediction', 'confidence', 'stop_condition'},
    'reveal': {'round', 'result', 'source', 'url', 'coverage_gap'},
    'close': {'round', 'decision', 'reason'},
    'decline-gate': {'reason'},
    'commit': {'action', 'due', 'stop_if', 'method', 'why_not_smoke_test'},
    'resolve': {'commitment', 'outcome', 'observed'},
    'show': set(),
}


HELP = {
    'kind': "open: prediction (a founder's forecast) or gate (a stop test)",
    'question': "open: what is being tested, in the founder's words",
    'position': "open: the founder's current position, in their words",
    'prediction': "open, prediction: the founder's number, count or choice; leave out with confidence if they decline",
    'confidence': "open, prediction: the founder's confidence, integer 0-100",
    'stop-condition': "open, gate: what would make the founder stop",
    'round': "reveal, close: round id such as R-001",
    'result': "reveal: what the research found; for a gate, the assistant's strongest counter-argument",
    'coverage-gap': "reveal: instead of a source, what was searched and what failed",
    'decision': "close: the founder's decision: continue, change or stop",
    'reason': "close, decline-gate: the founder's reason",
    'action': "commit: the accepted action, in the founder's words",
    'due': "commit: due date as YYYY-MM-DD",
    'stop-if': "commit: result at which the founder stops",
    'method': "commit: smoke_test, responder_interview, other_interview or other",
    'why-not-smoke-test': "commit: required for other_interview: why not a smoke test",
    'commitment': "resolve: commitment id such as C-001",
    'outcome': "resolve: done, not_done or dropped",
    'observed': "resolve: what actually happened",
}
EPILOG = """commands:
  open          record a prediction (or a declined one) or a gate round
  reveal        add the saved research result to a round
  close         record the founder's decision on a revealed round
  decline-gate  record that the founder declined a gate, with their reason
  commit        record an assignment the founder accepted
  resolve       record whether a commitment was done, not done or dropped
  show          print the whole log as JSON
"""
REQUIRED = {
    'open': ('kind', 'question', 'position'),
    'reveal': ('round', 'result'),
    'close': ('round', 'decision', 'reason'),
    'decline-gate': ('reason',),
    'commit': ('action', 'due', 'stop-if', 'method'),
    'resolve': ('commitment', 'outcome', 'observed'),
}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, epilog=EPILOG)
    parser.add_argument('command', choices=['open', 'reveal', 'close', 'decline-gate', 'commit', 'resolve', 'show'])
    parser.add_argument('--workspace', type=Path, required=True, help='project folder that holds the case')
    parser.add_argument('--case', required=True, help='registered case id')
    for flag, text in HELP.items():
        parser.add_argument('--' + flag, default=None, type=int if flag == 'confidence' else None, help=text)
    parser.add_argument('--source', action='append', help='reveal: saved research file proving the result, as a path relative to the business folder (it holds cases/ and market_research/), under market_research/ or cases/<case>/market_research/, or a closed experiment card; repeat per file')
    parser.add_argument('--url', action='append', help='reveal: whole address found in a source file; repeat per address')
    args = parser.parse_args(argv)
    try:
        ws = args.workspace
        if (ws / cases.PROJECT).exists() and cases.load(ws / cases.PROJECT).get('controller_kind') == 'umbrella':
            ws = cases.safe(ws, cases.read_project(ws)['subprojects']['business']['path'])
        a, case = args.command, args.case
        for dest in set().union(*USED.values()) - USED[a]:
            if getattr(args, dest) is not None:
                raise ValueError(f'--{dest.replace("_", "-")} does not apply to {a}')
        missing = [f'--{f}' for f in REQUIRED.get(a, ()) if getattr(args, f.replace('-', '_')) is None]
        if a == 'open' and args.kind == 'gate' and args.stop_condition is None:
            missing.append('--stop-condition')
        if missing:
            raise ValueError(f'{a} needs ' + ', '.join(missing))
        if a == 'show':
            print(cases.encoded(read_log(ws, case)), end='')
            return 0
        if a == 'open':
            record = open_round(ws, case, kind=args.kind, question=args.question, position=args.position,
                                prediction=args.prediction, confidence=args.confidence, stop_condition=args.stop_condition)
        elif a == 'reveal':
            record = reveal(ws, case, args.round, result=args.result, sources=args.source or [], urls=args.url or [],
                            coverage_gap=args.coverage_gap or '')
        elif a == 'close':
            record = close_round(ws, case, args.round, decision=args.decision, reason=args.reason)
        elif a == 'decline-gate':
            record = decline_gate(ws, case, reason=args.reason)
        elif a == 'commit':
            record = commit_to(ws, case, action=args.action, due=args.due, stop_if=args.stop_if,
                               method=args.method, why_not_smoke_test=args.why_not_smoke_test or '')
        else:
            record = resolve_commitment(ws, case, args.commitment, outcome=args.outcome, observed=args.observed)
        print(cases.encoded(record) + _line(a, record))
        return 0
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, ' '.join(str(exc).split()) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
