"""Shared synthetic inputs for the differentiation-needs tests. No real customer data."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

NEED = {
    "id": "U1",
    "outcome": "Minimise the cash I must part with this month to get cover",
    "evidence_ids": ["e1"],
    "perspectives": ["customer"],
    "attribution": "customer_stated",
    "need_family": "economic",
    "felt_form": "An annual premium feels worse than a monthly charge",
    "unmetness_class": "dissatisfied",
    "decision_modes": ["delegator", "validator"],
}
SYNTHESIS = {
    "schema_version": 2,
    "topic": "cover for consultants",
    "status": "scoped",
    "topic_led_evidence_ids": ["e1"],
    "entity_led_evidence_ids": [],
    "customer_needs": [NEED, {**{k: v for k, v in NEED.items() if k not in {"need_family", "felt_form", "unmetness_class", "decision_modes"}}, "id": "U2", "outcome": "Reduce the chance | a claim is refused"}],
    "solution_requirements": [],
}
LANE_A = {"name": "Acme Cover", "url": "https://acme.example", "primary_lane": "competitive_market", "verification_status": "verified"}
LANE_B = {"name": "Foreign Analog", "url": "https://analog.example", "primary_lane": "similar_company", "verification_status": "verified"}
UNVERIFIED = {"name": "Maybe Cover", "url": "https://maybe.example", "primary_lane": "uncertain"}
LENSES = ("evidence_grounding", "sequencing_compliance", "customer_trust_compliance", "constraint_fit", "testability", "need_fit_felt_now", "incumbent_conflict")
MANDATES = ("economic", "risk_and_blame", "effort_and_handoffs", "access_and_nonconsumption", "contrarian_incumbent_conflict")


def write_synthesis(base: Path, synthesis: dict | None = None) -> Path:
    path = base / "customer-voc-synthesis.json"
    path.write_text(json.dumps(SYNTHESIS if synthesis is None else synthesis), encoding="utf-8")
    return path


def scores(value: int = 3, **overrides: int) -> dict:
    return {lens: {"score": overrides.get(lens, value), "citation": f"U1 / {lens} assumption"} for lens in LENSES}


def hypothesis(identifier: str = "H1", status: str = "investigate", **overrides) -> dict:
    row = {
        "id": identifier,
        "mandate": "economic",
        "statement": "For consultants who dread an annual premium, a monthly fixed cover, unlike annual policies, because of direct distribution.",
        "u_ids": ["U1"],
        "need_family": "economic",
        "felt_form": "An annual premium feels worse than a monthly charge",
        "mechanism": "monthly subscription",
        "structural_advantage": "direct distribution without broker commission",
        "incumbent_conflict": "commission_cut",
        "riskiest_assumption": "Monthly billing does not raise churn",
        "target_group": "Consultants in their first two years who want a recommendation",
        "serves_modes": ["delegator"],
        "excludes_modes": ["self_directed"],
        "sufficiency": {"required_customers": None, "reachable_customers": None, "status": "unknown", "basis": "Group size not yet measured; required customers follow the contribution calculation."},
        "judge": {"scores": scores(), "fatal_flaw": "", "rationale": "Evidence is a single reviewed account."},
        "status": status,
        "evidence_strength": "opinion",
        "next_test": "Monthly versus annual price presentation split",
    }
    row.update(overrides)
    return row


def report(synthesis_path: Path, hypotheses: list[dict] | None = None, **overrides) -> dict:
    data = {
        "schema_version": 1,
        "basis": "hypothesis",
        "decision_question": "Where can a new entrant differentiate for independent consultants?",
        "voc_synthesis_sha256": hashlib.sha256(synthesis_path.read_bytes()).hexdigest(),
        "whitespace_matrix": "whitespace-matrix.md",
        "mandates": [{"mandate": m, "outcome": "hypotheses" if m == "economic" else "none_in_family", **({} if m == "economic" else {"reason": "Reviewed evidence shows adequate service for this family."})} for m in MANDATES],
        "hypotheses": [hypothesis()] if hypotheses is None else hypotheses,
    }
    data.update(overrides)
    return copy.deepcopy(data)
