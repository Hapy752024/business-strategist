"""The overview table of the improvement log lists every entry once, with the entry's own priority and status."""
import re
from collections import Counter
from pathlib import Path

LOG = Path(__file__).resolve().parents[1] / 'evals/workflow-improvements.md'
STATUSES = {'open', 'in_progress', 'blocked', 'deferred', 'resolved'}


def rows(text):
    return re.findall(r'^\| (WF-\d{3}) \| (P[123]) \| (\w+) \|', text, re.M)


def entries(text):
    """(id, priority, status) per entry; None where an older entry does not state it."""
    found = []
    for ident, body in re.findall(r'^### (WF-\d{3}) — [^\n]*\n(.*?)(?=^#{2,3} |\Z)', text, re.M | re.S):
        both = re.search(r'Priority/status: (P\d)/(\w+)', body)
        priority = both[1] if both else (m := re.search(r'Priority: (P\d)', body)) and m[1]
        status = both[2] if both else (m := re.search(r'Status: (\w+)', body)) and m[1]
        found.append((ident, priority, status))
    return found


def problems(text):
    table, listed = rows(text), entries(text)
    out = [f'{i}: {n} entries' for i, n in Counter(e[0] for e in listed).items() if n > 1]
    out += [f'{i}: {n} table rows' for i, n in Counter(r[0] for r in table).items() if n > 1]
    by_id = {i: (p, s) for i, p, s in table}
    out += [f'{i}: table row without an entry' for i in by_id.keys() - {e[0] for e in listed}]
    out += [f'{i}: unknown status {s}' for i, _, s in table if s not in STATUSES]
    for ident, priority, status in listed:
        if ident not in by_id:
            out.append(f'{ident}: no table row')
            continue
        for stated, shown in zip((priority, status), by_id[ident]):
            if stated and stated != shown:
                out.append(f'{ident}: entry says {stated}, table says {shown}')
    return sorted(out)


def test_every_entry_matches_its_table_row():
    text = LOG.read_text(encoding='utf-8')
    assert len(entries(text)) >= 49  # the patterns still find the entries
    assert problems(text) == []


def test_a_mismatch_is_reported():
    row, entry = '| WF-001 | P2 | open | A | B |\n', '### WF-001 — B\n\n- Priority/status: P2/open. More.\n'
    assert problems(row + entry) == []
    assert problems(entry) == ['WF-001: no table row']
    assert problems(row) == ['WF-001: table row without an entry']
    assert problems(row + entry.replace('/open', '/resolved')) == ['WF-001: entry says resolved, table says open']
    assert problems(row + entry + entry) == ['WF-001: 2 entries']
    assert problems(row + row + entry) == ['WF-001: 2 table rows']
