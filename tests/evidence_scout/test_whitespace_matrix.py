#!/usr/bin/env python3
"""Deterministic structural tests for the whitespace matrix scaffolder."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from differentiation_fixtures import LANE_A, LANE_B, NEED, SYNTHESIS, UNVERIFIED, write_synthesis
SCRIPT = ROOT / "scripts" / "evidence_scout" / "build_whitespace_matrix.py"

RECORDS = [
    {"source": "reddit", "source_url": "https://reddit.com/r/x/1", "retrieved_at": "2026-08-01", "evidence_type": "pain", "text": "I spend hours reconciling invoices every month", "strength": "weak", "relevance": "relevant", "source_intent": "user_pain"},
    {"source": "reddit", "source_url": "https://reddit.com/r/x/2", "retrieved_at": "2026-08-01", "evidence_type": "pain", "text": "Should I switch accountants?", "strength": "medium", "relevance": "relevant", "comment_intent": "decision_question"},
    {"source": "reddit", "source_url": "https://reddit.com/r/x/3", "retrieved_at": "2026-08-01", "evidence_type": "noise", "text": "spam", "strength": "weak", "relevance": "irrelevant"},
]

COMPETITORS = [
    {"name": "Acme Books", "url": "https://acme.example", "competitor_type_hint": "direct_broker_candidate"},
    {"name": "Ledgerly", "url": "https://ledgerly.example", "competitor_type_hint": "direct_broker_candidate"},
]


def run_script(out_path: Path, evidence: Path, competitors: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--topic", "pet care",
            "--evidence-jsonl", str(evidence),
            "--competitors-json", str(competitors),
            "--out", str(out_path),
        ],
        capture_output=True,
        text=True,
    )


class WhitespaceMatrixTests(unittest.TestCase):
    def test_matrix_scaffold(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            evidence = base / "evidence.jsonl"
            evidence.write_text("\n".join(json.dumps(r) for r in RECORDS) + "\n", encoding="utf-8")
            competitors = base / "competitors.json"
            competitors.write_text(json.dumps(COMPETITORS), encoding="utf-8")
            out_path = base / "whitespace-matrix.md"

            result = run_script(out_path, evidence, competitors)
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            self.assertEqual(summary["pains"], 2)  # irrelevant record excluded
            self.assertEqual(summary["competitors"], 2)

            matrix = out_path.read_text(encoding="utf-8")
            self.assertIn("| Pain (from evidence) | Strength | Source | Acme Books | Ledgerly |", matrix)
            self.assertIn("P1: I spend hours reconciling invoices every month", matrix)
            self.assertIn("unknown | unknown |", matrix)
            self.assertIn("## Candidate White Spots", matrix)
            self.assertIn("unscored, not unserved", matrix)

    def test_missing_competitors_fails_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            evidence = base / "evidence.jsonl"
            evidence.write_text(json.dumps(RECORDS[0]) + "\n", encoding="utf-8")
            result = run_script(base / "out.md", evidence, base / "missing.json")
            self.assertEqual(result.returncode, 1)
            self.assertIn("no competitors", result.stderr)


class NeedMatrixTests(unittest.TestCase):
    def run_needs(self, base: Path, competitors: list, synthesis=None, out: Path | None = None) -> subprocess.CompletedProcess:
        synthesis_path = write_synthesis(base, synthesis)
        competitors_path = base / "competitors.json"
        competitors_path.write_text(json.dumps(competitors), encoding="utf-8")
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--topic", "cover", "--voc-synthesis", str(synthesis_path),
             "--competitors-json", str(competitors_path), "--out", str(out or base / "matrix.md")],
            capture_output=True, text=True,
        )

    def test_rows_are_u_needs_with_analyst_columns_unknown(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            result = self.run_needs(base, [LANE_A])
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            self.assertEqual((summary["needs"], summary["competitors"]), (2, 1))
            matrix = (base / "matrix.md").read_text(encoding="utf-8")
            self.assertIn("| Need | Family | Modes | Unmetness | Felt form | Opportunity | Acme Cover | Felt now | Mechanisms | Structural advantage | Incumbent conflict | Verdict |", matrix)
            self.assertIn("U1: Minimise the cash", matrix)
            self.assertIn("| economic | delegator, validator | dissatisfied |", matrix)
            self.assertIn("| not_measured | unknown | unknown | unknown | unknown | unknown | unknown |", matrix)
            self.assertIn("Reduce the chance \\| a claim", matrix)
            self.assertIn("| unknown | unknown | unknown | not_measured |", matrix)

    def test_only_verified_lane_a_become_columns(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            result = self.run_needs(base, {"entities": [LANE_A, LANE_B, UNVERIFIED]})
            self.assertEqual(result.returncode, 0, result.stderr)
            summary = json.loads(result.stdout)
            self.assertEqual((summary["competitors"], summary["excluded_competitors"]), (1, 2))
            matrix = (base / "matrix.md").read_text(encoding="utf-8")
            self.assertNotIn("Foreign Analog", matrix)
            self.assertNotIn("| Maybe Cover", matrix)

    def test_no_verified_lane_a_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            result = self.run_needs(Path(temporary), [LANE_B])
            self.assertEqual(result.returncode, 1)
            self.assertIn("verified Lane A", result.stderr)

    def test_missing_needs_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            out = base / "matrix.md"
            result = self.run_needs(base, [LANE_A], {**SYNTHESIS, "customer_needs": []}, out)
            self.assertEqual(result.returncode, 1)
            self.assertIn("reviewed customer needs", result.stderr)
            self.assertFalse(out.exists())

    def test_measured_opportunity_is_shown_with_sample(self) -> None:
        need = {**NEED, "importance_satisfaction": {"source": "survey", "n": 40, "importance": 8.0, "satisfaction": 3.0, "opportunity": 13.0, "sample_ref": "responses.csv"}}
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            result = self.run_needs(base, [LANE_A], {**SYNTHESIS, "customer_needs": [need]})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("13.0 (n=40)", (base / "matrix.md").read_text(encoding="utf-8"))

    def test_group_scores_replace_the_blended_score(self) -> None:
        groups = [{"group": "delegator", "source": "survey", "n": 40, "importance": 8.0, "satisfaction": 3.0, "opportunity": 13.0, "sample_ref": "r.csv"},
                  {"group": "self_directed", "source": "survey", "n": 32, "importance": 3.0, "satisfaction": 6.0, "opportunity": 3.0, "sample_ref": "r.csv"}]
        need = {**NEED, "importance_satisfaction_by_group": groups}
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            result = self.run_needs(base, [LANE_A], {**SYNTHESIS, "customer_needs": [need]})
            self.assertEqual(result.returncode, 0, result.stderr)
            matrix = (base / "matrix.md").read_text(encoding="utf-8")
            self.assertIn("delegator 13.0 (n=40); self_directed 3.0 (n=32)", matrix)
            self.assertIn("Split a need into one row per mode", matrix)

    def test_needs_or_evidence_input_is_required(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            competitors = base / "competitors.json"
            competitors.write_text(json.dumps([LANE_A]), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), "--topic", "x", "--competitors-json", str(competitors), "--out", str(base / "o.md")], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn("--voc-synthesis", result.stderr)


if __name__ == "__main__":
    unittest.main()
