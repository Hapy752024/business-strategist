#!/usr/bin/env python3
"""Apply untrusted claim-falsifier verdicts to a copy of a reviewed claim ledger.

The reviewed ledger is never rewritten. Outputs, beside it:
- claim-ledger.falsified.json: publishable claims plus quarantined (falsified) claims with reasons
- falsification-report.json / falsification-report.md: per-claim verdict, evidence, searches and action

falsified -> quarantined (excluded from publishable claims, not deleted)
weakened  -> confidence downgraded one level (high > medium > low > unresolved)
survived  -> unchanged; means only "no disconfirming evidence found within N searches"
inconclusive -> unchanged
No verdict can raise confidence.

Draft basis (no reviewed ledger): `--draft-claims <json>` applies the same rules to claims the agent
extracted from its draft business case or insights. Outputs are `draft-claims.falsified.json` and
`draft-falsification-report.json/.md`, all labelled `basis: "draft"`; they never collide with the
reviewed-ledger outputs that publication_claims.py enforces, and they never make a claim ledger-bound.
"""

from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import jsonschema

try:
    from scripts.evidence_scout.export_claims_for_falsification import is_material, load_draft_claims, load_ledger
except ModuleNotFoundError:  # direct script execution
    from export_claims_for_falsification import is_material, load_draft_claims, load_ledger

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = ROOT / "schemas/falsification-verdicts.schema.json"
LEVELS = ["unresolved", "low", "medium", "high"]
SURVIVED_PHRASE = re.compile(r"no disconfirming evidence found within (\d+) searches", re.I)
CONFIRMATION_WORDS = re.compile(r"\b(confirm|verif|validat)", re.I)
LEDGER_NAME = "claim-ledger.falsified.json"
REPORT_NAME = "falsification-report"
DRAFT_LEDGER_NAME = "draft-claims.falsified.json"
DRAFT_REPORT_NAME = "draft-falsification-report"
DRAFT_BASIS_LINE = "Basis: draft claims, not ledger-bound."


class FalsificationInputError(ValueError):
    """Verdict input failed validation; nothing was written."""


def _rank(level: Any) -> int:
    return LEVELS.index(level) if level in LEVELS else 0


def downgrade(level: str) -> str:
    return LEVELS[max(_rank(level) - 1, 0)]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normalized_search(query: str) -> str:
    return " ".join(query.casefold().split())


def validate_verdicts(data: Any, ledger: dict[str, dict[str, Any]], exported: set[str], *,
                      source_name: str = "the reviewed ledger", draft: bool = False) -> list[str]:
    """Return all problems with an untrusted verdict file; empty means accepted."""
    validator = jsonschema.Draft202012Validator(json.loads(SCHEMA.read_text(encoding="utf-8")))
    errors = []
    for e in sorted(validator.iter_errors(data), key=lambda e: list(map(str, e.absolute_path))):
        where = "/".join(map(str, e.absolute_path)) or "<root>"
        if e.validator == "minItems" and e.absolute_path and e.absolute_path[-1] == "evidence":
            errors.append(f"{where}: falsified/weakened verdicts require at least one dated evidence item")
        else:
            errors.append(f"schema: {where}: {e.message}")
    if errors:
        return errors
    seen: set[str] = set()
    usage = Counter(query for item in data["verdicts"] for query in {_normalized_search(q) for q in item["searches_run"]})
    for item in data["verdicts"]:
        cid = item["claim_id"]
        if cid in seen:
            errors.append(f"duplicate verdict for claim id {cid}")
        seen.add(cid)
        if cid not in ledger:
            errors.append(f"unknown claim id {cid}: not in {source_name}")
            continue
        if cid not in exported:
            errors.append(f"claim id {cid} was not in the exported claims set given to the falsifier")
        current = ledger[cid].get("confidence")
        proposed = item.get("proposed_confidence")
        # A draft claim without a confidence has nothing to upgrade; the proposal is ignored, never applied.
        unset = draft and "confidence" not in ledger[cid]
        if proposed is not None and not unset and _rank(proposed) > _rank(current):
            errors.append(f"{cid}: verdict tries to upgrade confidence {current} -> {proposed}; falsification never upgrades")
        if item["verdict"] == "survived":
            queries = [_normalized_search(q) for q in item["searches_run"]]
            if len(set(queries)) < len(queries):
                errors.append(f"{cid}: survived verdict repeats a search; each search must be distinct")
            shared = sorted(q for q in set(queries) if usage[q] > 1)
            if shared:
                errors.append(f"{cid}: survived verdict shares a search with another claim; run claim-specific searches: {'; '.join(shared)}")
            match = SURVIVED_PHRASE.search(item["rationale"])
            if not match:
                errors.append(f"{cid}: survived rationale must state 'no disconfirming evidence found within N searches', not confirmation")
            elif int(match.group(1)) != len(item["searches_run"]):
                errors.append(f"{cid}: survived rationale says {match.group(1)} searches but searches_run lists {len(item['searches_run'])}")
            if CONFIRMATION_WORDS.search(item["rationale"]):
                errors.append(f"{cid}: survived rationale must not claim confirmation, verification or validation")
    return errors


def _note(rationale: str, text: str) -> str:
    return f"{rationale.rstrip()} Falsification: {text}".strip()


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Claim falsification report", "",
        *([DRAFT_BASIS_LINE + " Outputs never upgrade a claim or replace a reviewed ledger.", ""]
          if report.get("basis") == "draft" else []),
        f"Checked at {report['checked_at']}; budget {report['search_budget_per_claim']} searches per claim.",
        "`survived` means no disconfirming evidence was found within the search budget. It does not confirm a claim or raise its confidence.", "",
        "| Claim | Verdict | Action | Confidence | Evidence |", "|---|---|---|---|---|",
    ]
    for row in report["claims"]:
        ev = "; ".join(f"[{e['date']}]({e['url']})" for e in row["evidence"]) or "none"
        lines.append(f"| {row['claim_id']} | {row['verdict']} | {row['action']} | {row['confidence_before']} -> {row['confidence_after']} | {ev} |")
    for row in report["claims"]:
        if row["evidence"]:
            lines += ["", f"## {row['claim_id']}: {row['verdict']}", "", row["claim"], ""]
            lines += [f"- {e['date']} {e['url']}: \"{e['quote']}\"" for e in row["evidence"]]
    if report["not_checked"]:
        lines += ["", "Not checked: " + ", ".join(report["not_checked"])]
    if report["warnings"]:
        lines += ["", "Warnings:"] + [f"- {w}" for w in report["warnings"]]
    return "\n".join(lines) + "\n"


def exported_ids(claims_export: Path | None, rows: list[dict[str, Any]]) -> set[str]:
    """Claim ids the falsifier was given: from the export file, else recomputed materiality."""
    if claims_export is None:
        return {str(row["claim_id"]) for row in rows if is_material(row)}
    data = json.loads(Path(claims_export).read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise FalsificationInputError(f"{claims_export}: not a falsification claims export")
    return {str(row.get("claim_id")) for row in data["claims"] if isinstance(row, dict)}


def apply(ledger: Path, verdicts: Path, out_dir: Path | None = None, checked_at: str | None = None,
          claims_export: Path | None = None) -> dict[str, Any]:
    ledger = Path(ledger)
    rows = load_ledger(ledger)
    return _apply(rows, ledger, Path(verdicts), out_dir, checked_at, exported_ids(claims_export, rows),
                  basis="reviewed_ledger", names=(LEDGER_NAME, REPORT_NAME), source_name="the reviewed ledger")


def apply_draft(draft: Path, verdicts: Path, out_dir: Path | None = None, checked_at: str | None = None,
                claims_export: Path | None = None) -> dict[str, Any]:
    """Fallback without a reviewed ledger: same rules on draft claims, outputs labelled basis: draft."""
    draft = Path(draft).resolve()  # the report names the exact draft file its digest binds
    rows = [{"claim_id": r["claim_id"], "claim": r["text"], **{k: v for k, v in r.items() if k not in {"claim_id", "text"}}}
            for r in load_draft_claims(draft)]
    exported = ({str(r["claim_id"]) for r in rows} if claims_export is None
                else exported_ids(claims_export, rows))
    return _apply(rows, draft, Path(verdicts), out_dir, checked_at, exported, basis="draft",
                  names=(DRAFT_LEDGER_NAME, DRAFT_REPORT_NAME), source_name="the draft claims")


def _apply(rows: list[dict[str, Any]], ledger: Path, verdicts: Path, out_dir: Path | None, checked_at: str | None,
           exported: set[str], *, basis: str, names: tuple[str, str], source_name: str) -> dict[str, Any]:
    by_id = {str(row["claim_id"]): row for row in rows}
    try:
        data = json.loads(verdicts.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise FalsificationInputError(f"verdict file is not valid JSON: {exc}") from exc
    errors = validate_verdicts(data, by_id, exported, source_name=source_name, draft=basis == "draft")
    if errors:
        raise FalsificationInputError("rejected verdicts:\n- " + "\n- ".join(errors))

    checked_at = checked_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    budget = data["search_budget_per_claim"]
    verdict_by_id = {item["claim_id"]: item for item in data["verdicts"]}
    publishable, quarantined, entries, warnings = [], [], [], []
    for source in rows:
        cid = str(source["claim_id"])
        row = copy.deepcopy(source)
        item = verdict_by_id.get(cid)
        if item is None:
            publishable.append(row)
            continue
        before = row.get("confidence")
        kind = item["verdict"]
        if len(item["searches_run"]) > budget:
            warnings.append(f"{cid}: {len(item['searches_run'])} searches exceed the stated budget of {budget}")
        if kind == "falsified":
            action, after = "quarantined", before
            quarantined.append({"claim": row, "reason": f"falsified by adversarial search on {checked_at}: {item['rationale']}",
                                "evidence": item["evidence"]})
        elif kind == "weakened":
            if before is None and basis == "draft":
                after, action = None, "weakened (draft claim has no confidence to downgrade; qualify it in the text)"
                row["falsification_status"] = "weakened"
            else:
                after = downgrade(before)
                action = f"downgraded {before} -> {after}"
                row["confidence"] = after
                row["confidence_rationale"] = _note(row.get("confidence_rationale", ""), f"weakened on {checked_at}; downgraded {before} -> {after}.")
            publishable.append(row)
        else:
            after = before
            action = "unchanged (no upgrade)" if kind == "survived" else "unchanged (inconclusive)"
            publishable.append(row)
        entries.append({
            "claim_id": cid, "claim": row.get("claim", ""), "verdict": kind, "evidence": item["evidence"],
            "searches_run": item["searches_run"], "pages_opened": item.get("pages_opened", []), "rationale": item["rationale"],
            "falsification_checked_at": checked_at, "action": action,
            "confidence_before": before, "confidence_after": after,
        })

    out_dir = Path(out_dir) if out_dir else ledger.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger_name, report_name = names
    counts = {k: sum(1 for e in entries if e["verdict"] == k) for k in ("falsified", "weakened", "survived", "inconclusive")}
    provenance = {"basis": basis, "source_ledger": str(ledger), "source_ledger_sha256": _sha256(ledger),
                  "verdicts_sha256": _sha256(verdicts), "checked_at": checked_at}
    outputs = {"ledger": str(out_dir / ledger_name), "report_json": str(out_dir / f"{report_name}.json"),
               "report_md": str(out_dir / f"{report_name}.md")}
    report = {"schema_version": 1, **provenance, "search_budget_per_claim": budget, "counts": counts,
              "claims": entries, "not_checked": sorted(exported - verdict_by_id.keys()),
              "warnings": warnings, "outputs": outputs}
    falsified_ledger = {"schema_version": 1, **provenance, "claims": publishable, "quarantined": quarantined}
    if Path(outputs["ledger"]).resolve() == ledger.resolve():
        raise FalsificationInputError("refusing to overwrite the source claims")
    Path(outputs["ledger"]).write_text(json.dumps(falsified_ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    Path(outputs["report_json"]).write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    Path(outputs["report_md"]).write_text(render_markdown(report), encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--ledger", type=Path, help="Reviewed claim-ledger.json (read only; preferred when it exists)")
    source.add_argument("--draft-claims", type=Path, help="Fallback without a ledger: draft claims JSON; outputs basis: draft")
    parser.add_argument("--verdicts", type=Path, required=True, help="claim-falsifier JSON output (untrusted)")
    parser.add_argument("--claims", type=Path, help="The falsification-claims.json export given to the agent (default: recompute material claims)")
    parser.add_argument("--out-dir", type=Path, help="Defaults to the ledger's directory")
    args = parser.parse_args()
    try:
        run = apply_draft if args.draft_claims else apply
        report = run(args.draft_claims or args.ledger, args.verdicts, args.out_dir, claims_export=args.claims)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps({"basis": report["basis"], "counts": report["counts"], "not_checked": len(report["not_checked"]), "outputs": report["outputs"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
