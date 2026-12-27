"""Sparring log: predictions, gate arguments and commitments, recorded without edits."""
import html
import itertools
import json
import os
import re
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


def card(p, status, result, name='E-one.json'):
    f = p / 'cases/a/experiments' / name
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({'id': 'E-one', 'status': status, 'result': result}))
    return 'cases/a/experiments/' + name


def test_own_closed_experiment_is_a_source_but_planned_card_and_log_are_not(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='6 bookings', sources=['cases/a/sparring-log.json'])
    for status, result in (('planned', None), ('approved', None), ('running', None), ('closed', None)):
        with pytest.raises(ValueError, match='accepted'):
            s.reveal(p, 'a', r['id'], result='x', sources=[card(p, status, result)])
    s.reveal(p, 'a', r['id'], result='6 bookings', sources=[card(p, 'closed', {'counts': {'booked': 6}})])


def test_generated_files_are_not_evidence(tmp_path):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    c.publish_assumptions(p, 'a', {'revision': 1, 'owner_module': 'idea-grill', 'entries': []}, 'seed', 'seed')
    smoke = p / 'cases/a/market_research/smoke'
    smoke.mkdir(parents=True)
    for name in ('message-variants.json', 'budget-approval.json', 'budget.approval.json', 'experiment-card.json', 'smoke-test-plan.md'):
        (smoke / name).write_text('{"a": "real looking text"}')
    (smoke / 'responders.json').write_text('[]\n')
    bad = ['cases/a/assumptions.json', 'cases/a/market_research/manifest.json', 'cases/a/case_insights.md',
           'cases/a/market_research/smoke/responders.json'] + ['cases/a/market_research/smoke/' + n for n in (
               'message-variants.json', 'budget-approval.json', 'budget.approval.json', 'experiment-card.json', 'smoke-test-plan.md')]
    for src in bad:
        with pytest.raises(ValueError, match='accepted'):
            s.reveal(p, 'a', r['id'], result='x', sources=[src])
    (smoke / 'responders.json').write_text('[{"count": 3}]')
    s.reveal(p, 'a', r['id'], result='x', sources=['cases/a/market_research/smoke/responders.json'])


def test_other_case_folder_is_not_allowed(tmp_path):
    p = topic(tmp_path); c.add_case(p, 'b', 'B'); r = s.open_round(p, 'a', **PRED)
    f = p / 'cases/b/market_research/x.json'; f.parent.mkdir(parents=True, exist_ok=True); f.write_text('{"x": 1}')
    with pytest.raises(ValueError, match='accepted'):
        s.reveal(p, 'a', r['id'], result='x', sources=['cases/b/market_research/x.json'])


@pytest.mark.parametrize('content', [' \n\t ', '{}', '[]', ' {} \n'])
def test_blank_and_empty_container_files_are_not_evidence(tmp_path, content):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research/blank.json').write_text(content)
    with pytest.raises(ValueError, match='source'):
        s.reveal(p, 'a', r['id'], result='x', sources=['market_research/blank.json'])


A = 'https://example.com/a'


def reveal_url(tmp_path, content, url, name='x.json'):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research' / name).write_text(content)
    return s.reveal(p, 'a', r['id'], result='x', sources=['market_research/' + name], urls=[url])


ACCEPT = [  # (decoded text, cited address)
    (f'[x]({A})', A), (f'Read {A}.', A), (f'(see {A}), then', A), (f'<a href="{A}">x</a>', A),
    (f'[{A}]({A})', A), (f'[![i](https://cdn.x/i.png)]({A})', A), (f'[a]({A})[b](https://x.com/b)', A),
    (f'[a]({A}), [b](https://x.com/b)', A), (f'[a]({A}) | [b](https://x.com/b)', A), (f'[1]({A})text after', A),
    (f'`{A}`', A), (f'|{A}|b|', A), (f'\u201c{A}\u201d', A), (f'\u300c{A}\u300d', A), (f'{A}\u3002', A),
    (f'{A} \u2026', A), (f'{A} ... more', A), (f'[x]({A})\u2026', A), (f'[x]({A})...', A), (f'{A}.. ', A),
    (f'{A}\u2026 {A}', A), (f'{A}\u2014more', A), (f'{A},https://x.com/b', A), (f'{A},https://x.com/b', 'https://x.com/b'),
    (f'{A}.)', A), (f"'{A}'", A), (f'**{A}**', A), (f'{A}', A), (f'link:{A}', A), (f'href={A}', A),
    ('https://example.com/?a=1&b=2', 'https://example.com/?a=1&b=2'),
    ('https://example.com/caf\u00e9', 'https://example.com/caf\u00e9'),
    ('https://r.com/?u=https://b.com/x', 'https://r.com/?u=https://b.com/x'),
    ('https://en.wikipedia.org/wiki/Foo_(bar)', 'https://en.wikipedia.org/wiki/Foo_(bar)'),
]
REJECT = [
    ('link: ' + A, 'link'), (A, 'example.com/a'), (A, 'ftp://example.com/a'), (A, 'https://'), (A, 'https://example.com/a b'),
    ('https://example.com/?a=1&b=2', 'https://example.com/?a=1'),
    ('https://example.com/caf\u00e9', 'https://example.com/caf'),
    ('https://r.com/?u=https://b.com/x', 'https://b.com/x'),
    # A shortened display form is not the address.
    *[(f'see {A}{tail}', A) for tail in ('\u2026', '...', '....', '\u2026 here', '... here', '.\u2026', '?...', '...)', '\u2026"', '...bc')],
    *[(f'see {A}{tail} here', A) for tail in ('(b', ',b', ';b', ':b', '&b=1', 'bc', '/', '#x', '%20b', '!b', '$b', "'b", '*b', '.html', '\u00e9')],
]


@pytest.mark.parametrize('mode', ['plain', 'json'])
@pytest.mark.parametrize('content,url', REJECT)
def test_url_check_rejects_non_urls_and_longer_addresses(tmp_path, mode, content, url):
    name, body = ('x.md', content) if mode == 'plain' else ('x.json', json.dumps({'u': content}))
    with pytest.raises(ValueError):
        reveal_url(tmp_path, body, url, name=name)


@pytest.mark.parametrize('mode', ['plain', 'json'])
@pytest.mark.parametrize('content,url', ACCEPT)
def test_url_check_accepts_whole_addresses_in_markdown_and_prose(tmp_path, mode, content, url):
    name, body = ('x.md', content) if mode == 'plain' else ('x.json', json.dumps({'u': content}))
    assert reveal_url(tmp_path, body, url, name=name)['urls'] == [url]


@pytest.mark.parametrize('body,url,ok', [
    ('"https://example.com/?a=1\\u0026b=2"', 'https://example.com/?a=1', False),
    ('{"u": "https://example.com/?a=1\\u0026b=2"}', 'https://example.com/?a=1&b=2', True),
    ('{"u": "https://example.com/caf\\u00e9"}', 'https://example.com/caf', False),
    ('{"u": "https://example.com/caf\\u00e9"}', 'https://example.com/caf\u00e9', True),
    ('{"u": "https:\\/\\/example.com\\/a"}', A, True),
    ('{"u": "https://example.com/a"}\n{"v": 1}\n', A, True),
    ('{"p": "{\\"u\\": \\"https://example.com/?a=1\\\\u0026b=2\\"}"}', 'https://example.com/?a=1', False),
    ('{"p": "{\\"u\\": \\"https://example.com/?a=1\\\\u0026b=2\\"}"}', 'https://example.com/?a=1&b=2', True),
    ('<a href="https://example.com/?a=1&amp;b=2">x</a>', 'https://example.com/?a=1&b=2', True),
    ('<a href="https://example.com/?a=1&amp;b=2">x</a>', 'https://example.com/?a=1', False),
])
def test_url_check_decodes_json_escapes_nested_json_and_html(tmp_path, body, url, ok):
    if ok:
        assert reveal_url(tmp_path, body, url)['urls'] == [url]
    else:
        with pytest.raises(ValueError):
            reveal_url(tmp_path, body, url)


ENTITY_NAMES = ['section', 'params', 'gtin', 'lt', 'quote', 'sect', 'para', 'gt', 'ltv', 'laquo', 'quot', 'nbsp', 'amp', 'copy']


@pytest.mark.parametrize('mode', ['plain', 'json'])
@pytest.mark.parametrize('name', ENTITY_NAMES)
def test_entity_look_alikes_in_a_query_do_not_truncate_the_address(tmp_path, mode, name):
    full = f'https://shop.com/s?a=1&{name}=2'
    body = full if mode == 'plain' else json.dumps({'u': full})
    with pytest.raises(ValueError):
        reveal_url(tmp_path, body, 'https://shop.com/s?a=1', name='x.md' if mode == 'plain' else 'x.json')
    assert reveal_url(tmp_path, body, full, name='x.md' if mode == 'plain' else 'x.json')['urls'] == [full]


@pytest.mark.parametrize('mode', ['plain', 'json'])
@pytest.mark.parametrize('entity', ['&amp;', '&#38;', '&#x26;'])
def test_complete_entities_are_decoded(tmp_path, mode, entity):
    text = f'<a href="https://shop.com/s?a=1{entity}b=2">x</a>'
    body = text if mode == 'plain' else json.dumps({'u': text})
    name = 'x.md' if mode == 'plain' else 'x.json'
    assert reveal_url(tmp_path, body, 'https://shop.com/s?a=1&b=2', name=name)['urls']
    with pytest.raises(ValueError):
        reveal_url(tmp_path, body, 'https://shop.com/s?a=1', name=name)


@pytest.mark.parametrize('body,url,ok', [
    (A + '\\nnext line', A, True),
    ('line ' + A + '\\\nnext', A, True),
    ('{\\"u\\": \\"' + A + '\\"}', A, True),
    (A + '\\u0026b=2', A, False),
    (json.dumps({'p': A + '\\u0026b=2'}), A, False),
    *[(A + tail, A, False) for tail in ('\\_b', '\\\\_b', '\\-b', '\\x26b=2', '\\\\u0026b=2', "\\'b", '\\.b', '.\\_b')],
    *[(A + tail, A, True) for tail in ('\\tnext', '\\r\\nnext', '.\\nnext', '\\\\\\"', '\\')],
    (f'{A}\\nhttps://x.com/b\\n', 'https://x.com/b', True),
    ('https://r.com/a\\_b?u=https://x.com/b', 'https://x.com/b', False),
    ('https://r.com/\u00e9?u=https://x.com/b', 'https://x.com/b', False),
    (f"['{A}','https://x.com/b']", 'https://x.com/b', True),
])
def test_backslash_ends_an_address_only_as_an_escaped_break_or_quote(tmp_path, body, url, ok):
    if ok:
        assert reveal_url(tmp_path, body, url, name='x.md')['urls'] == [url]
    else:
        with pytest.raises(ValueError):
            reveal_url(tmp_path, body, url, name='x.md' if body.startswith('http') else 'x.json')


# The property behind the tables: a source proves an address only as a whole, never a shorter one.
ADDRESSES = [
    'https://example.com/foo_bar_baz/page-2.html', 'https://sub.example.co.uk:8080/~user/a+b/@me/$x!y/*/z/',
    'https://example.com/s?a=1&b=2&section=3&params=4&lt=5&copy=6&notit=7&amp=8',
    'https://example.com/?q=a%20b%2Fc&u=https%3A%2F%2Fx.com%2Fy#frag-1_2', 'https://example.com/app#/route/1?tab=x;y=1,2',
    'https://en.wikipedia.org/wiki/Foo_(bar)_baz_(qux)', 'https://example.com/?f[0]=a&f[]=b&g={1,2}&h=(a(b)c)',
    "https://example.com/it's/a...b/v1.2.3/12:30", 'https://web.archive.org/web/2020/https://example.com/a',
    'https://example.com/caf\u00e9/\u6771\u4eac/\U0001f600/x', 'https://b\u00fccher.example/stra\u00dfe?name=\u00fc&t=\u00e9',
    'https://en.wikipedia.org/wiki/Michelson\u2013Morley_experiment', 'https://ja.wikipedia.org/wiki/\u30b8\u30e7\u30f3\u30fb\u30ec\u30ce\u30f3',
    'https://example.com/it\u2019s-here', 'https://ca.wikipedia.org/wiki/Paral\u00b7lel', 'http://localhost/new/next/tab/read_',
    # Addresses that contain a listed exception:
    'https://example.com/what?', 'https://example.com/a)b', 'https://example.com/x\u2014y\u2026z\u3002w',
    'https://example.com/wait...', 'https://example.com/a.)b', 'https://example.com/css?family=Roboto|Open+Sans', 'https://example.com/a,https://x.com/b',
]
# The only ways the rest of an address may begin after an accepted prefix. Each one is forced by an ACCEPT case.
STOPS = "[.,;:!?'*\u2019\u2013]"
EXCEPTIONS = {
    'sentence punctuation ends the address': r'(?!.*\.\.\.)' + STOPS + '+$',  # Read A.
    'closing bracket without a partner': STOPS + r'*[)\]}]',            # [1](A)text after; A.)
    'typographic punctuation': STOPS + '*[\u2014\u3002]',               # A\u2014more
    'table separator': STOPS + r'*\|',                                  # |A|b|
    'comma directly before another address': r'[,;]https?://',          # A,https://x.com/b
}


def exception(prefix, rest):
    for name, pattern in EXCEPTIONS.items():
        if m := re.match(pattern, rest):
            pair = {')': '(', ']': '[', '}': '{'}.get(m.group()[-1])
            if pair is None or prefix.count(pair) <= prefix.count(m.group()[-1]):
                return name
    return None


def accepted_prefixes(full, texts):
    """(prefix, rest, exception or None) for every shorter valid address that the texts seem to prove."""
    for end in range(len('http://x'), len(full)):
        prefix, rest = full[:end], full[end:]
        if s._occurs(prefix, texts) and is_address(prefix):
            yield prefix, rest, exception(prefix, rest)


def md(text):
    return re.sub(r'([\\`*_{}\[\]()#+\-.!~&|])', r'\\\1', text)


def esc(value, amp='\\u0026', **kw):
    return json.dumps(value, **kw).replace('&', amp)


def twice(u, **kw):
    return '<script>var d = "' + json.dumps(esc({'u': u, 'v': 1}, **kw))[1:-1] + '";</script>'


FORMS = {  # name: (writer, must the full address be accepted?)
    'sentence': (lambda u: f'Please read {u} today.', True),
    'sentence end': (lambda u: f'Please read {u}.\nThen more.', True),
    'brackets': (lambda u: f'Sources ({u}), and more.', True),
    'markdown link': (lambda u: f'See [the page]({u})and more.', True),
    'markdown link, escaped text': (lambda u: f'- [{md(u)}]({u})\n', True),
    'markdown escaped only': (lambda u: f'Read {md(u)} now', False),
    'markdown minimal escapes': (lambda u: 'Read ' + re.sub(r'([_*~&#])', r'\\\1', u) + ' now', False),
    'html': (lambda u: f'<a href="{html.escape(u)}">{html.escape(u)}</a>', True),
    'html numeric': (lambda u: '<a href="' + u.replace('&', '&#38;') + '">x</a>', True),
    'json': (lambda u: json.dumps({'u': u}), True),
    'json raw unicode': (lambda u: json.dumps({'u': u}, ensure_ascii=False), True),
    'json all escapes': (lambda u: esc({'u': u}).replace('/', '\\/'), True),
    'json with markdown': (lambda u: json.dumps({'markdown': f'Read {md(u)} now\n[{md(u)}]({u})'}), True),
    'json with escaped markdown only': (lambda u: json.dumps({'markdown': f'Read {md(u)}\nnow'}), False),
    'json with html': (lambda u: json.dumps({'html': f'<a href="{html.escape(u)}">x</a>'}), True),
    'json in json': (lambda u: json.dumps({'p': esc({'u': u})}), True),
    'json in json in json': (lambda u: json.dumps({'p': json.dumps([esc({'u': u})])}), True),
    'json lines': (lambda u: json.dumps({'u': u}) + '\n' + esc({'v': [u]}) + '\n', True),
    'json lines in json': (lambda u: json.dumps({'p': esc({'u': u}) + '\n' + esc({'v': 1})}), False),
    'json in script': (lambda u: f'<script>var d = {esc({"u": u})};</script>', True),
    'json twice in script': (twice, False),
    'json twice in script, raw unicode': (lambda u: twice(u, ensure_ascii=False), False),
    'json thrice in script': (lambda u: '<script>' + json.dumps(twice(u)) + '</script>', False),
    'hex escapes in script': (lambda u: "<script>u = '" + u.replace('&', '\\x26').replace('=', '\\x3d') + "';</script>", False),
    'hex escapes in json': (lambda u: json.dumps({'js': "u = '" + u.replace('&', '\\x26').replace('=', '\\x3d') + "'"}), False),
}


def is_address(url):
    try:
        s._check_url(url)
    except ValueError:
        return False
    return True


def test_only_whole_addresses_are_accepted_in_every_form(tmp_path):
    p = topic(tmp_path)
    source, used, problems = p / 'market_research/x.txt', set(), []
    for form, (write, must_accept) in FORMS.items():
        for full in ADDRESSES:
            source.write_text(write(full), encoding='utf-8')
            _, texts, _ = s._source(p, 'a', 'market_research/x.txt')
            if must_accept and not s._occurs(full, texts):
                problems.append(f'{form}: rejected {full}')
            for prefix, rest, name in accepted_prefixes(full, texts):
                used.add(name)
                if name is None:
                    problems.append(f'{form}: accepted {prefix} + {rest}')
    assert not problems, f'{len(problems)} problems\n' + '\n'.join(problems)
    assert used == set(EXCEPTIONS)   # no exception is listed without need


def test_no_character_pair_opens_a_prefix_hole():
    """The same property for every one- and two-character sequence inside an address, in every form."""
    chars = "a&=;:,!?_-.()[]{}'*~%$#/+@|n\u00e9\u2013\u2014\u2019\u30fb"
    for pair in [*chars, *map(''.join, itertools.product(chars, repeat=2))]:
        full = f'https://e.co/x{pair}z'
        for form, (write, _) in FORMS.items():
            text = write(full)
            holes = [x for x in accepted_prefixes(full, s._searchable(text, s._parsed(text))) if x[2] is None]
            assert not holes, (form, holes)


def test_deeply_nested_brackets_are_plain_text(tmp_path):
    assert reveal_url(tmp_path, '[' * 200_000 + ' ' + A, A, name='x.md')['urls'] == [A]
    assert reveal_url(tmp_path, '[' * 990 + '"' + A + '"' + ']' * 990, A)['urls'] == [A]


def test_large_sources_are_checked_quickly(tmp_path):
    import time
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research/many.json').write_text(json.dumps([f'comment {i} &section=1' for i in range(60_000)]))
    (p / 'market_research/near.md').write_text('https://example.com/ab ' * 220_000)
    start = time.monotonic()
    for src in ('many.json', 'near.md'):
        with pytest.raises(ValueError, match='not found'):
            s.reveal(p, 'a', r['id'], result='x', sources=['market_research/' + src], urls=[A])
    assert time.monotonic() - start < 3


@pytest.mark.parametrize('content', ['\ufeff', '\u00a0', 'null', '""', '\ufeffnull', ' \u00a0\n'])
def test_files_with_no_content_are_not_evidence(tmp_path, content):
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    (p / 'market_research/blank.json').write_text(content, encoding='utf-8')
    with pytest.raises(ValueError, match='empty'):
        s.reveal(p, 'a', r['id'], result='x', sources=['market_research/blank.json'])


def test_sources_are_stored_with_digests(tmp_path):
    import hashlib
    p = topic(tmp_path); r = s.open_round(p, 'a', **PRED)
    out = s.reveal(p, 'a', r['id'], result='4%', sources=[SRC])
    assert out['sources'] == [SRC]
    assert out['source_digests'] == {SRC: hashlib.sha256((p / SRC).read_bytes()).hexdigest()}


def test_empty_case_id_is_rejected_everywhere(tmp_path):
    p = topic(tmp_path)
    calls = [lambda: s.read_log(p, ''), lambda: s.open_round(p, '', **PRED), lambda: s.reveal(p, '', 'R-001', result='x', sources=[SRC]),
             lambda: s.decline_gate(p, '', reason='x'), lambda: s.close_round(p, '', 'R-001', decision='stop', reason='x'),
             lambda: s.commit_to(p, '', action='x', due='2027-01-15', stop_if='x'),
             lambda: s.resolve_commitment(p, '', 'C-001', outcome='done', observed='x'), lambda: s.gate_ready(p, '', 'R-001')]
    for call in calls:
        with pytest.raises(ValueError, match='case'):
            call()
    assert not (p / 'sparring-log.json').exists()


def test_only_the_latest_gate_counts(tmp_path):
    p = topic(tmp_path)
    gate = dict(kind='gate', question='Continue?', position='Two paid pilots.', stop_condition='No third by March.')
    old = s.open_round(p, 'a', **gate)
    s.reveal(p, 'a', old['id'], result='Friends.', sources=[SRC]); s.close_round(p, 'a', old['id'], decision='continue', reason='Go.')
    assert s.gate_ready(p, 'a', old['id'])
    new = s.open_round(p, 'a', **gate)
    s.reveal(p, 'a', new['id'], result='Friends.', sources=[SRC]); s.close_round(p, 'a', new['id'], decision='stop', reason='No.')
    with pytest.raises(ValueError, match=new['id']):
        s.gate_ready(p, 'a', old['id'])


def test_cli_commit_requires_method_and_rejects_foreign_flags(tmp_path):
    p = topic(tmp_path)
    base = ['--workspace', str(p), '--case', 'a']
    commit = ['commit', *base, '--action', 'Call five brokers', '--due', '2027-01-15', '--stop-if', 'no reply']
    out = cli(*commit)
    assert out.returncode == 2 and 'method' in out.stderr and len(out.stderr.strip().splitlines()) == 1
    assert cli(*commit, '--method', 'other').returncode == 0
    out = cli(*commit, '--method', 'other', '--result', 'x')
    assert out.returncode == 2 and '--result' in out.stderr and len(out.stderr.strip().splitlines()) == 1
    assert cli('show', *base, '--reason', 'x').returncode == 2


def test_cli_every_instruction_line(tmp_path, ):
    p = topic(tmp_path); ws = ['--workspace', str(p), '--case', 'a']
    def run(*a):
        out = cli(*a, *ws); assert out.returncode == 0, out.stderr
        return out.stdout.splitlines()[-1]
    L = s.LINES
    assert run('open', '--kind', 'prediction', '--question', 'q', '--position', 'p', '--prediction', '3%', '--confidence', '70') == L['predict']
    assert run('reveal', '--round', 'R-001', '--result', 'r', '--source', SRC, '--source', SRC, '--url', URL, '--url', URL) == L['reveal']
    assert run('close', '--round', 'R-001', '--decision', 'change', '--reason', 'x') == L['record']
    assert run('open', '--kind', 'prediction', '--question', 'q', '--position', 'p') == L['declined_open']
    assert run('reveal', '--round', 'R-002', '--result', 'r', '--source', SRC) == L['declined']
    assert run('open', '--kind', 'gate', '--question', 'q', '--position', 'p', '--stop-condition', 's') == L['gate']
    assert run('reveal', '--round', 'R-003', '--result', 'r', '--source', SRC) == L['decide']
    assert run('decline-gate', '--reason', 'decided') == L['record']
    assert run('commit', '--action', 'a', '--due', '2027-01-15', '--stop-if', 's', '--method', 'other') == L['record']
    assert run('resolve', '--commitment', 'C-001', '--outcome', 'done', '--observed', 'o') == L['record']
    assert s.read_log(p, 'a')['rounds'][0]['urls'] == [URL]
    assert L['declined_open'] == 'Run reveal with the saved result file, or with --coverage-gap if nothing was found.'
    assert L['declined'] == 'Tell the founder the result and its meaning. No comparison is possible; do not press.'


def test_cli_resolves_an_umbrella_workspace(tmp_path):
    from scripts import subprojects
    root = tmp_path / 'umb'; subprojects.initialize(root, 'T')
    biz = subprojects.start(root, 'business', 'T')
    biz = Path(biz) if not isinstance(biz, Path) else biz
    c.add_case(biz, 'a', 'A')
    out = cli('open', '--workspace', str(root), '--case', 'a', '--kind', 'prediction', '--question', 'q', '--position', 'p')
    assert out.returncode == 0, out.stderr
    assert (biz / 'cases/a/sparring-log.json').is_file()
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
    assert out.stdout.splitlines()[-1] == 'Show the founder these recorded words, then run reveal with the saved result file.'
    assert json.loads(out.stdout.rsplit('\n', 2)[0])['id'] == 'R-001'
    shown = cli('show', '--workspace', str(p), '--case', 'a')
    assert shown.returncode == 0 and json.loads(shown.stdout)['rounds'][0]['prediction'] == '30%'


def test_cli_unknown_case_exits_2_with_one_line(tmp_path):
    out = cli('show', '--workspace', str(topic(tmp_path)), '--case', 'nope')
    assert out.returncode == 2 and len(out.stderr.strip().splitlines()) == 1


def test_cli_help_explains_every_flag_and_missing_flags_are_named_together(tmp_path):
    h = ' '.join(cli('--help').stdout.split())
    for word in ('founder', 'assistant', 'prediction', 'confidence', 'smoke_test', 'continue', 'done',
                 'relative to the business folder', 'market_research/', 'closed experiment card', 'decline-gate'):
        assert word in h, word
    import argparse
    parser = []
    orig = argparse.ArgumentParser.parse_args
    argparse.ArgumentParser.parse_args = lambda self, *a, **k: (parser.append(self), (_ for _ in ()).throw(SystemExit(0)))[1]
    try:
        with pytest.raises(SystemExit):
            s.main(['show', '--workspace', '.', '--case', 'a'])
    finally:
        argparse.ArgumentParser.parse_args = orig
    actions = [x for x in parser[0]._actions if x.option_strings and x.dest != 'help']
    assert len(actions) >= 20
    for x in actions:
        assert (x.help or '').strip(), x.option_strings
    p = topic(tmp_path)
    out = cli('open', '--workspace', str(p), '--case', 'a', '--kind', 'prediction')
    assert out.returncode == 2 and '--question' in out.stderr and '--position' in out.stderr
    out = cli('commit', '--workspace', str(p), '--case', 'a')
    assert out.returncode == 2 and all(f in out.stderr for f in ('--action', '--due', '--stop-if', '--method'))


def test_declined_prediction_lines_read_in_sequence_and_prediction_rejects_stop_condition(tmp_path):
    p = topic(tmp_path)
    with pytest.raises(ValueError, match='stop_condition'):
        s.open_round(p, 'a', kind='prediction', question='q', position='p', prediction='1', confidence=5, stop_condition='x')
    out = cli('open', '--workspace', str(p), '--case', 'a', '--kind', 'prediction', '--question', 'q', '--position', 'p',
              '--stop-condition', 'x')
    assert out.returncode == 2 and 'stop' in out.stderr


def umbrella(tmp_path):
    from scripts import subprojects
    root = tmp_path / 'repo/projects/topic'
    business = Path(subprojects.start(root, 'business', 'T'))
    c.add_case(business, 'a', 'A')
    (business / 'market_research').mkdir(exist_ok=True)
    (business / SRC).write_text(json.dumps({'link': URL}))
    return business


@pytest.mark.parametrize('written', [
    SRC, './' + SRC, 'business-analysis/' + SRC, 'topic/business-analysis/' + SRC, 'projects/topic/business-analysis/' + SRC,
    'projects/topic/business-analysis/cases/../' + SRC, '{root}/' + SRC])
def test_source_path_may_be_written_from_any_folder_above(tmp_path, monkeypatch, written):
    business = umbrella(tmp_path)
    monkeypatch.chdir(tmp_path / 'repo')
    r = s.open_round(business, 'a', **PRED)
    done = s.reveal(business, 'a', r['id'], result='4%', sources=[written.format(root=business), SRC], urls=[URL])
    assert done['sources'] == [SRC] and list(done['source_digests']) == [SRC]


def test_source_path_may_be_written_from_the_current_folder(tmp_path, monkeypatch):
    business = umbrella(tmp_path)
    monkeypatch.chdir(business / 'market_research')
    r = s.open_round(business, 'a', **PRED)
    assert s.reveal(business, 'a', r['id'], result='4%', sources=['serper.json'])['sources'] == [SRC]


def test_ambiguous_source_path_is_read_from_the_business_root(tmp_path, monkeypatch):
    business = umbrella(tmp_path)
    inner = business / 'market_research/market_research'
    inner.mkdir()
    (inner / 'serper.json').write_text('{"other": 1}')
    monkeypatch.chdir(business / 'market_research')  # from here SRC would name the inner file
    r = s.open_round(business, 'a', **PRED)
    assert s.reveal(business, 'a', r['id'], result='4%', sources=[SRC], urls=[URL])['sources'] == [SRC]


@pytest.mark.parametrize('written', ['business-analysis/project-manifest.json', 'projects/topic/market_research/x.json',
                                     'projects/topic/business-analysis/market_research/link.json',
                                     'projects/topic/business-analysis/linked/serper.json',
                                     'projects/topic/business-analysis/cases/a/market_research/manifest.json',
                                     'projects/topic/business-analysis/cases/a/sparring-log.json', 'market_research/nope.json'])
def test_every_way_of_writing_a_path_keeps_the_source_rules(tmp_path, monkeypatch, written):
    business = umbrella(tmp_path)
    outside = tmp_path / 'repo/projects/topic/market_research'
    outside.mkdir()
    (outside / 'x.json').write_text('{"x": 1}')
    (business / 'market_research/link.json').symlink_to(outside / 'x.json')
    (business / 'linked').symlink_to(business / 'market_research')
    monkeypatch.chdir(tmp_path / 'repo')
    r = s.open_round(business, 'a', **PRED)
    with pytest.raises(ValueError, match='accepted sources') as caught:
        s.reveal(business, 'a', r['id'], result='4%', sources=[written])
    assert f'paths are relative to {business}' in str(caught.value)
