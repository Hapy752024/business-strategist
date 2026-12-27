#!/usr/bin/env python3
"""Import smoke-test signups into an experiment result draft and an anonymised responder ledger.

Rows are reduced to one person (the preset's id field) at their furthest stage, so
event-per-row exports count each person once. Counts are cumulative per variant and channel:
a person who reached `booked` also counts as identified, exposed, clicked, responded and eligible.
A click alone is `clicked`; only a person who left contact details is `responded`.
Rows with an unknown variant, missing channel or unmapped stage are reported, never counted.
Names, emails and other identity fields are never copied; responder ids are salted SHA256
prefixes (salt kept in `responders.salt` beside the ledger) and segment fit is limited to
fit / out_of_segment / unresolved. The raw export holds names and emails: keep it outside `projects/`,
because project folders are saved to a repository. A source inside a project folder is refused.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEGMENT_FIT = {'fit', 'out_of_segment', 'unresolved'}
STAGES = ('identified', 'exposed', 'clicked', 'responded', 'eligible', 'booked', 'attended', 'usable_incident')


def load_presets(root: Path = ROOT) -> dict:
    return json.loads((Path(root) / 'config/responder-import-presets.json').read_text())['presets']


def _field(row: dict, dotted: str | None):
    """Read a flat key, or walk a dotted path through nested objects when no flat key matches."""
    if not dotted:
        return None
    if dotted in row:
        return row[dotted]
    value = row
    for part in dotted.split('.'):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def _empty() -> dict:
    return {stage: 0 for stage in STAGES}


def _text(value) -> str:
    return '' if value is None else str(value).strip()


def _pseudonym(ident: str, salt: str) -> str:
    return 'R-' + hashlib.sha256((salt + '\0' + ident).encode()).hexdigest()[:12]


def import_rows(rows: list[dict], mapping: dict, variants: set[str], salt: str = '') -> tuple[list[dict], dict, list[dict]]:
    people, order, unmapped = {}, [], []
    for index, row in enumerate(rows):
        variant = _text(_field(row, mapping['variant_field']))
        channel = _text(_field(row, mapping['channel_field']))
        raw_stage = _text(_field(row, mapping['stage_field']))
        if variant not in variants:
            unmapped.append({'row': index, 'reason': f'unknown variant {variant or "<empty>"}'})
            continue
        if not channel:
            unmapped.append({'row': index, 'reason': 'missing channel'})
            continue
        stage = mapping['stage_values'].get(raw_stage)
        if stage not in STAGES:
            unmapped.append({'row': index, 'reason': f'unknown stage {raw_stage or "<empty>"}'})
            continue
        ident = _text(_field(row, mapping['id_field'])) or f'row-{index}'
        fit = _text(_field(row, mapping.get('segment_fit_field')))
        person = people.get(ident)
        if person is None:
            people[ident] = person = {'variant': variant, 'source': channel, 'stage': stage, 'segment_fit': 'unresolved'}
            order.append(ident)
        elif STAGES.index(stage) > STAGES.index(person['stage']):
            person['stage'] = stage
        if fit in SEGMENT_FIT and fit != 'unresolved':
            person['segment_fit'] = fit
    responders, counts = [], {}
    for ident in order:
        person = people[ident]
        funnel = counts.setdefault(person['variant'], {}).setdefault(person['source'], _empty())
        for name in STAGES[:STAGES.index(person['stage']) + 1]:
            funnel[name] += 1
        responders.append({'id': _pseudonym(ident, salt), **person})
    return responders, counts, unmapped


def _ledger_salt(ledger: Path) -> str:
    path = _salt_path(ledger)
    if not _stored_salt(path):
        path.write_text(secrets.token_hex(16) + '\n')
    return _stored_salt(path)


def _salt_path(ledger: Path) -> Path:
    return ledger.with_name(ledger.stem + '.salt')


def _stored_salt(path: Path) -> str:
    return path.read_text().strip('\0 \t\r\n') if path.is_file() else ''


def merge_people(existing: list[dict], imported: list[dict], nameless: set[str] = frozenset()) -> tuple[list[dict], int, int]:
    """(ledger rows, new people, changed people). A known person only moves forward; hand-entered data stays.

    ``nameless`` ids come from a row number, so a match may be someone else: such a row changes nothing."""
    known = {r.get('id'): r for r in existing}
    new, changed = [], 0
    for person in imported:
        row = known.get(person['id'])
        if row is None:
            new.append(person)
            continue
        if person['id'] in nameless:
            continue
        update = {}
        if row.get('stage') in STAGES and STAGES.index(person['stage']) > STAGES.index(row['stage']):
            update['stage'] = person['stage']
        if person['segment_fit'] != 'unresolved' and row.get('segment_fit') in (None, '', 'unresolved'):
            update['segment_fit'] = person['segment_fit']
        row.update(update)
        changed += bool(update)
    return existing + new, len(new), changed


def _cases():
    try:
        from scripts import case_workspace as cases
    except ModuleNotFoundError:
        sys.path.insert(0, str(ROOT))
        from scripts import case_workspace as cases
    return cases


def _inside_project(source: Path) -> bool:
    """True when the path, as given or with symlinks resolved, lies in projects/ or any project workspace."""
    folders = (ROOT / 'projects', (ROOT / 'projects').resolve())
    for path in (Path(os.path.abspath(source)), source.resolve()):
        if any(path.is_relative_to(folder) for folder in folders):
            return True
        try:
            if _cases().locate_publication(path.parent):
                return True
        except ValueError:  # a damaged or migrating project is still a project
            return True
    return False


def _default_ledger(card_path: Path, card: dict) -> Path | None:
    ref = card.get('responders_ref')
    if not ref:
        return None
    path = Path(ref['path'])
    if path.is_absolute():
        return path
    cases = _cases()
    owner = cases.locate(card_path.absolute().parent)
    if owner is None:
        raise SystemExit('card is outside a business workspace; pass --responders explicitly')
    return cases.safe(Path(owner), ref['path'])


def read_source(path: Path) -> list[dict]:
    if path.suffix == '.csv':
        with path.open(newline='', encoding='utf-8') as fh:
            return list(csv.DictReader(fh))
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
        raise ValueError('JSON source must be a list of objects')
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--card', required=True, type=Path, help='Draft or published experiment card JSON')
    ap.add_argument('--source', required=True, type=Path, help='CSV or JSON export, kept outside projects/')
    ap.add_argument('--preset', required=True, choices=sorted(load_presets()))
    ap.add_argument('--out', required=True, type=Path, help='Result draft for experiment-close')
    ap.add_argument('--responders', type=Path, help='Responder ledger to update; defaults to the card responders_ref path')
    ap.add_argument('--allow-unmapped', action='store_true')
    a = ap.parse_args(argv)
    if _inside_project(a.source):
        print(f'refused: {a.source} is inside a project folder, which is saved to a repository, and a raw export holds names and '
              f'emails. Move it outside projects/, for example to ~/private-exports/{a.source.name}, and pass that path as --source. '
              'If the file was already saved to the project repository, moving it does not remove it from the history. '
              'Nothing was imported.', file=sys.stderr)
        return 2
    card = json.loads(a.card.read_text())
    ledger = a.responders or _default_ledger(a.card, card)
    existing = json.loads(ledger.read_text()) if ledger is not None and ledger.is_file() else []
    if existing and not _stored_salt(_salt_path(ledger)):
        print(f'refused: {ledger} already lists people, but its salt {_salt_path(ledger)} is missing or empty. With a new salt every '
              'person would get a new id and be counted twice. Restore that file from a backup of this computer; it is never saved '
              'to the project repository. If it is lost, move the ledger aside, put [] in its place, import the full export again '
              'and copy hand-entered notes over. Nothing was imported.', file=sys.stderr)
        return 2
    salt = _ledger_salt(ledger) if ledger is not None else secrets.token_hex(16)
    rows, mapping = read_source(a.source), load_presets()[a.preset]
    responders, counts, unmapped = import_rows(rows, mapping, set(card['variants']), salt)
    skipped = {item['row'] for item in unmapped}
    nameless = {_pseudonym(f'row-{i}', salt) for i, row in enumerate(rows)
                if i not in skipped and not _text(_field(row, mapping['id_field']))}
    for item in unmapped:
        print(f"unmapped row {item['row']}: {item['reason']}", file=sys.stderr)
    if unmapped and not a.allow_unmapped:
        return 1
    if ledger is not None:
        people, new, changed = merge_people(existing, responders, nameless)
        ledger.write_text(json.dumps(people, indent=2) + '\n')
    a.out.write_text(json.dumps({'counts': counts, 'interpretation': None, 'assumption_updates': [],
                                 'limits': ['Volunteer signups, not customers.'] + (
                                     [f'{len(unmapped)} rows were not mapped and not counted.'] if unmapped else [])},
                                indent=2) + '\n')
    print(a.out)
    if ledger is not None:
        print(f'{ledger}: new people: {new}, known people changed: {changed}')
    if nameless:
        print(f'{len(nameless)} row{"" if len(nameless) == 1 else "s"} had no id: each counts as one person, and they cannot be followed between imports')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
