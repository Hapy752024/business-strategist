#!/usr/bin/env python3
"""Validate a differentiation-tournament hypotheses.json against the reviewed VOC synthesis.

Checks structure and honesty rules, not strategic truth. Exit 0 valid, 2 blocked.

Usage:
  python3 scripts/evidence_scout/validate_differentiation_hypotheses.py \
      --hypotheses <hypotheses.json> --voc-synthesis <customer-voc-synthesis.json> \
      [--falsification-report <draft-falsification-report.json>]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterator

from jsonschema import Draft202012Validator

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_customer_voc_synthesis import load_reviewed_needs

ROOT = Path(__file__).resolve().parents[2]
MANDATES = ("economic", "risk_and_blame", "effort_and_handoffs", "access_and_nonconsumption", "contrarian_incumbent_conflict")
MAX_PER_MANDATE = 3
PASSING_LENS_SCORE = 4
OPPOSING = {"self_directed", "delegator"}
VERDICT_SEVERITY = ["falsified", "inconclusive", "weakened", "survived"]
FORBIDDEN = re.compile(r"\bconfirmed\b", re.IGNORECASE)


def strings(value: Any, path: str = "") -> Iterator[tuple[str, str]]:
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from strings(item, f"{path}/{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from strings(item, f"{path}/{index}")


def check_mandates(data: dict, errors: list[str]) -> None:
    declared = {row["mandate"]: row for row in data["mandates"]}
    for mandate in MANDATES:
        if mandate not in declared:
            errors.append(f"mandate {mandate} has no recorded outcome")
    counts = Counter(row["mandate"] for row in data["hypotheses"])
    for mandate, row in declared.items():
        if row["outcome"] == "none_in_family":
            if not str(row.get("reason") or "").strip():
                errors.append(f"mandate {mandate}: none_in_family needs a reason")
            if counts[mandate]:
                errors.append(f"mandate {mandate}: none_in_family cannot carry hypotheses")
        elif not counts[mandate]:
            errors.append(f"mandate {mandate}: outcome hypotheses but none recorded")
        if counts[mandate] > MAX_PER_MANDATE:
            errors.append(f"mandate {mandate}: at most {MAX_PER_MANDATE} hypotheses allowed, got {counts[mandate]}")


def check_hypothesis(row: dict, known_u: set[str], report: dict | None, errors: list[str]) -> None:
    identifier, status = row["id"], row["status"]
    unknown = sorted(set(row["u_ids"]) - known_u)
    if unknown:
        errors.append(f"{identifier}: unknown need IDs {', '.join(unknown)}")
    if not row["u_ids"] and (row["judge"]["scores"]["evidence_grounding"]["score"] != 1 or status != "rejected"):
        errors.append(f"{identifier}: no U IDs requires evidence_grounding score 1 and status rejected")
    if status == "rejected" and not str(row.get("rejection_reason") or "").strip():
        errors.append(f"{identifier}: rejected needs a rejection_reason")
    if status != "rejected" and not row["next_test"].strip():
        errors.append(f"{identifier}: {status} needs a next_test")
    falsification = row.get("falsification")
    verdict = falsification["verdict"] if falsification else None
    if status == "survives_on_evidence":
        if verdict is None:
            errors.append(f"{identifier}: survives_on_evidence needs a claim-falsifier result in falsification")
        elif verdict == "inconclusive":
            errors.append(f"{identifier}: an inconclusive challenge must stay investigate")
        if row["evidence_strength"] == "none":
            errors.append(f"{identifier}: survives_on_evidence needs evidence_strength opinion, behavior or money")
    if verdict == "falsified" and status != "rejected":
        errors.append(f"{identifier}: a falsified hypothesis must be rejected")
    if falsification and report is not None:
        check_against_report(identifier, falsification, report, errors)


def check_against_report(identifier: str, falsification: dict, report: dict, errors: list[str]) -> None:
    """The stated verdict is self-reported; the falsifier's report decides."""
    verdicts = {str(row.get("claim_id")): row.get("verdict") for row in report.get("claims", [])}
    unchecked = {str(item) for item in report.get("not_checked", [])}
    claim_ids = set(falsification["claim_ids"])
    if claim_ids & unchecked:
        errors.append(f"{identifier}: claims listed as not_checked by the falsifier: {', '.join(sorted(claim_ids & unchecked))}")
    missing = sorted(claim_ids - unchecked - verdicts.keys())
    if missing:
        errors.append(f"{identifier}: claim IDs not in the falsification report: {', '.join(missing)}")
    found = [verdicts[claim] for claim in claim_ids if claim in verdicts]
    if found and not missing and not claim_ids & unchecked:
        worst = min(found, key=VERDICT_SEVERITY.index)
        if falsification["verdict"] != worst:
            errors.append(f"{identifier}: stated verdict {falsification['verdict']} disagrees with the falsifier report ({worst})")


def check_target(row: dict, errors: list[str]) -> None:
    identifier, status = row["id"], row["status"]
    serves, excludes = set(row["serves_modes"]), set(row["excludes_modes"])
    paths = str(row.get("separate_paths") or "").strip()
    if serves & excludes:
        errors.append(f"{identifier}: {', '.join(sorted(serves & excludes))} both served and excluded")
    if status != "rejected":
        if OPPOSING <= serves and not paths:
            errors.append(f"{identifier}: serving self_directed and delegator needs separate_paths or rejection")
        if not excludes and not paths:
            errors.append(f"{identifier}: excludes_modes must name who is not served, unless separate_paths explains the service line")
    sufficiency = row["sufficiency"]
    required, reachable, verdict = sufficiency["required_customers"], sufficiency["reachable_customers"], sufficiency["status"]
    if verdict == "not_enough" and status != "rejected":
        errors.append(f"{identifier}: sufficiency not_enough must be rejected")
    if verdict == "enough":
        if required is None or reachable is None:
            errors.append(f"{identifier}: sufficiency enough needs required_customers and reachable_customers")
        elif reachable < required:
            errors.append(f"{identifier}: sufficiency enough but reachable customers are fewer than required")


def check_judging(rows: list[dict], errors: list[str]) -> None:
    if len(rows) < 2:
        return
    if all(row["status"] == "survives_on_evidence" for row in rows):
        errors.append("judging failure: every hypothesis survived; the judge must challenge, not approve")
    if all(item["score"] >= PASSING_LENS_SCORE for row in rows for item in row["judge"]["scores"].values()):
        errors.append("judging failure: every hypothesis scored high on every lens")


def validate(data: Any, known_u: set[str], digest: str, report: dict | None) -> list[str]:
    errors = [f"{path}: forbidden word 'confirmed'; use survives_on_evidence wording" for path, text in strings(data) if FORBIDDEN.search(text)]
    schema = json.loads((ROOT / "schemas/differentiation-hypotheses.schema.json").read_text(encoding="utf-8"))
    schema_errors = [f"/{'/'.join(str(part) for part in error.absolute_path)}: {error.message}" for error in Draft202012Validator(schema).iter_errors(data)]
    if schema_errors:
        return errors + schema_errors
    if data["voc_synthesis_sha256"] != digest:
        errors.append("voc_synthesis_sha256 digest does not match the supplied VOC synthesis; rerun on current evidence")
    check_mandates(data, errors)
    rows = data["hypotheses"]
    ids = [row["id"] for row in rows]
    if len(ids) != len(set(ids)):
        errors.append("hypothesis IDs must be unique")
    if report is None and any(row.get("falsification") or row["status"] == "survives_on_evidence" for row in rows):
        errors.append("surviving or challenged hypotheses require --falsification-report from apply_falsification.py")
    for row in rows:
        check_hypothesis(row, known_u, report, errors)
        check_target(row, errors)
    check_judging(rows, errors)
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--hypotheses", type=Path, required=True)
    parser.add_argument("--voc-synthesis", type=Path, required=True)
    parser.add_argument("--falsification-report", type=Path, default=None, help="draft-falsification-report.json; omit only when every hypothesis was rejected.")
    args = parser.parse_args()
    counts: Counter = Counter()
    try:
        _, needs = load_reviewed_needs(args.voc_synthesis)
        data = json.loads(args.hypotheses.read_text(encoding="utf-8"))
        report = json.loads(args.falsification_report.read_text(encoding="utf-8")) if args.falsification_report else None
    except (ValueError, OSError) as error:
        errors = [str(error)]
    else:
        digest = hashlib.sha256(args.voc_synthesis.read_bytes()).hexdigest()
        errors = validate(data, {need["id"] for need in needs}, digest, report)
        if isinstance(data, dict) and isinstance(data.get("hypotheses"), list):
            counts = Counter(row.get("status") for row in data["hypotheses"] if isinstance(row, dict))
    print(json.dumps({"status": "blocked" if errors else "valid", "error_count": len(errors), "errors": errors, "status_counts": dict(counts)}, indent=2))
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
