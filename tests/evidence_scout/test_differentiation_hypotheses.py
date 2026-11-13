"""Contract for the differentiation-tournament output: three buckets, never 'confirmed'."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "evidence_scout" / "validate_differentiation_hypotheses.py"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from differentiation_fixtures import hypothesis, report, scores, write_synthesis  # noqa: E402


def run(base: Path, data: dict | None, synthesis: Path | None = None, falsified: dict | None = None):
    synthesis = synthesis or write_synthesis(base)
    data = report(synthesis) if data is None else data
    path = base / "hypotheses.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    command = [sys.executable, str(SCRIPT), "--hypotheses", str(path), "--voc-synthesis", str(synthesis)]
    if falsified is not None:
        falsified_path = base / "draft-falsification-report.json"
        falsified_path.write_text(json.dumps(falsified), encoding="utf-8")
        command += ["--falsification-report", str(falsified_path)]
    result = subprocess.run(command, capture_output=True, text=True)
    return result, json.loads(result.stdout)


def errors_for(base: Path, rows: list[dict], falsified: dict | None = None, **overrides) -> str:
    synthesis = write_synthesis(base)
    result, out = run(base, report(synthesis, rows, **overrides), synthesis, falsified)
    assert result.returncode == 2, out
    return "\n".join(out["errors"])


REJECTED = dict(status="rejected", rejection_reason="Fatal: incumbents already bundle this.", next_test="")
SURVIVOR = dict(status="survives_on_evidence", evidence_strength="behavior", falsification={"claim_ids": ["c1"], "verdict": "survived"})


def falsifier(verdict: str = "survived", claim_id: str = "c1", not_checked: tuple = ()) -> dict:
    return {"basis": "draft", "claims": [{"claim_id": claim_id, "verdict": verdict}], "not_checked": list(not_checked)}


FALSIFIED_OK = falsifier()


def test_valid_report_passes(tmp_path):
    result, out = run(tmp_path, None)
    assert result.returncode == 0, out
    assert out["status_counts"]["investigate"] == 1


def test_confirmed_word_fails_anywhere(tmp_path):
    row = hypothesis(judge={"scores": scores(), "fatal_flaw": "", "rationale": "Demand is Confirmed by posts."})
    assert "confirmed" in errors_for(tmp_path, [row])


def test_confirmed_status_is_not_a_bucket(tmp_path):
    assert "confirmed" in errors_for(tmp_path, [hypothesis(status="confirmed")])


def test_unknown_u_id_fails(tmp_path):
    assert "U9" in errors_for(tmp_path, [hypothesis(u_ids=["U9"])])


def test_missing_u_ids_must_score_one_and_be_rejected(tmp_path):
    assert "evidence_grounding" in errors_for(tmp_path, [hypothesis(u_ids=[])])
    grounded = hypothesis(u_ids=[], judge={"scores": scores(evidence_grounding=1), "fatal_flaw": "No U IDs", "rationale": "Ungrounded."}, **REJECTED)
    result, out = run(tmp_path, report(write_synthesis(tmp_path), [grounded, hypothesis("H2")]))
    assert result.returncode == 0, out


def test_score_needs_citation(tmp_path):
    bad = scores()
    bad["testability"]["citation"] = ""
    assert "testability" in errors_for(tmp_path, [hypothesis(judge={"scores": bad, "fatal_flaw": "", "rationale": "x"})])


def test_all_lenses_required(tmp_path):
    bad = scores()
    del bad["need_fit_felt_now"]
    assert "need_fit_felt_now" in errors_for(tmp_path, [hypothesis(judge={"scores": bad, "fatal_flaw": "", "rationale": "x"})])


def test_every_draft_passing_is_a_judging_failure(tmp_path):
    rows = [hypothesis("H1", **SURVIVOR), hypothesis("H2", **SURVIVOR)]
    assert "judging failure" in errors_for(tmp_path, rows, FALSIFIED_OK)


def test_uniformly_high_scores_are_a_judging_failure(tmp_path):
    rows = [hypothesis("H1", judge={"scores": scores(4), "fatal_flaw": "", "rationale": "x"}), hypothesis("H2", judge={"scores": scores(5), "fatal_flaw": "", "rationale": "x"})]
    assert "judging failure" in errors_for(tmp_path, rows)


def test_survivor_needs_falsification(tmp_path):
    rows = [hypothesis("H1", status="survives_on_evidence", evidence_strength="behavior"), hypothesis("H2", **REJECTED)]
    assert "falsification" in errors_for(tmp_path, rows)


def test_survivor_needs_falsified_claims_file(tmp_path):
    rows = [hypothesis("H1", **SURVIVOR), hypothesis("H2", **REJECTED)]
    assert "--falsification-report" in errors_for(tmp_path, rows)


def test_stated_verdict_must_match_the_falsifier_report(tmp_path):
    rows = [hypothesis("H1", **SURVIVOR), hypothesis("H2", **REJECTED)]
    assert "disagrees" in errors_for(tmp_path, rows, falsifier("inconclusive"))


def test_worst_claim_verdict_decides(tmp_path):
    rows = [hypothesis("H1", status="survives_on_evidence", evidence_strength="behavior", falsification={"claim_ids": ["c1", "c2"], "verdict": "survived"}), hypothesis("H2", **REJECTED)]
    report_data = {"claims": [{"claim_id": "c1", "verdict": "survived"}, {"claim_id": "c2", "verdict": "falsified"}], "not_checked": []}
    assert "disagrees" in errors_for(tmp_path, rows, report_data)


def test_unchecked_claim_cannot_support_survival(tmp_path):
    rows = [hypothesis("H1", **SURVIVOR), hypothesis("H2", **REJECTED)]
    assert "not_checked" in errors_for(tmp_path, rows, falsifier("survived", "other", ("c1",)))


def test_unknown_claim_id_fails(tmp_path):
    rows = [hypothesis("H1", **SURVIVOR), hypothesis("H2", **REJECTED)]
    assert "not in the falsification report" in errors_for(tmp_path, rows, falsifier("survived", "other"))


def test_all_rejected_needs_no_report(tmp_path):
    result, out = run(tmp_path, report(write_synthesis(tmp_path), [hypothesis("H1", **REJECTED), hypothesis("H2", **REJECTED)]))
    assert result.returncode == 0, out


def test_falsified_verdict_must_be_rejected(tmp_path):
    row = hypothesis(status="investigate", falsification={"claim_ids": ["c1"], "verdict": "falsified"})
    assert "must be rejected" in errors_for(tmp_path, [row], falsifier("falsified"))


def test_inconclusive_stays_investigate(tmp_path):
    rows = [hypothesis("H1", status="survives_on_evidence", evidence_strength="behavior", falsification={"claim_ids": ["c1"], "verdict": "inconclusive"}), hypothesis("H2", **REJECTED)]
    assert "inconclusive" in errors_for(tmp_path, rows, falsifier("inconclusive"))


def test_survivor_needs_real_evidence_strength(tmp_path):
    rows = [hypothesis("H1", status="survives_on_evidence", evidence_strength="none", falsification={"claim_ids": ["c1"], "verdict": "survived"}), hypothesis("H2", **REJECTED)]
    assert "evidence_strength" in errors_for(tmp_path, rows, FALSIFIED_OK)


def test_rejected_needs_reason_and_investigate_needs_test(tmp_path):
    assert "rejection_reason" in errors_for(tmp_path, [hypothesis(status="rejected", rejection_reason="", next_test="")])
    assert "next_test" in errors_for(tmp_path, [hypothesis(next_test="")])


def test_mandates_must_be_complete_and_none_needs_reason(tmp_path):
    synthesis = write_synthesis(tmp_path)
    data = report(synthesis)
    data["mandates"] = data["mandates"][:4]
    result, out = run(tmp_path, data, synthesis)
    assert result.returncode == 2 and "contrarian_incumbent_conflict" in "\n".join(out["errors"])
    data = report(synthesis)
    del data["mandates"][1]["reason"]
    result, out = run(tmp_path, data, synthesis)
    assert result.returncode == 2 and "reason" in "\n".join(out["errors"])


def test_at_most_three_per_mandate(tmp_path):
    rows = [hypothesis(f"H{i}") for i in range(1, 5)]
    assert "at most 3" in errors_for(tmp_path, rows)


def test_stale_synthesis_digest_fails(tmp_path):
    assert "digest" in errors_for(tmp_path, [hypothesis()], voc_synthesis_sha256="0" * 64)


def test_all_none_is_a_valid_no_opportunity_finding(tmp_path):
    synthesis = write_synthesis(tmp_path)
    data = report(synthesis, [])
    for row in data["mandates"]:
        row.update(outcome="none_in_family", reason="Adequately served on reviewed evidence.")
    result, out = run(tmp_path, data, synthesis)
    assert result.returncode == 0, out


def test_opposing_modes_need_separate_paths(tmp_path):
    row = hypothesis(serves_modes=["self_directed", "delegator"], excludes_modes=["disengaged"])
    assert "separate_paths" in errors_for(tmp_path, [row])
    ok = hypothesis(serves_modes=["self_directed", "delegator"], excludes_modes=[], separate_paths="Self-serve default with a priced done-for-you tier.")
    result, out = run(tmp_path, report(write_synthesis(tmp_path), [ok]))
    assert result.returncode == 0, out


def test_must_name_who_is_excluded(tmp_path):
    assert "excludes_modes" in errors_for(tmp_path, [hypothesis(excludes_modes=[])])


def test_mode_cannot_be_served_and_excluded(tmp_path):
    assert "both served and excluded" in errors_for(tmp_path, [hypothesis(serves_modes=["delegator"], excludes_modes=["delegator"])])


def test_target_group_is_required(tmp_path):
    row = hypothesis()
    del row["target_group"]
    assert "target_group" in errors_for(tmp_path, [row])


def test_not_enough_customers_must_be_rejected(tmp_path):
    row = hypothesis(sufficiency={"required_customers": 500, "reachable_customers": 100, "status": "not_enough", "basis": "Contribution model."})
    assert "not_enough" in errors_for(tmp_path, [row])


def test_enough_needs_numbers_that_add_up(tmp_path):
    missing = hypothesis(sufficiency={"required_customers": None, "reachable_customers": None, "status": "enough", "basis": "Feels large."})
    assert "required_customers" in errors_for(tmp_path, [missing])
    short = hypothesis(sufficiency={"required_customers": 500, "reachable_customers": 100, "status": "enough", "basis": "Contribution model."})
    assert "fewer" in errors_for(tmp_path, [short])


def test_small_group_that_is_enough_passes(tmp_path):
    row = hypothesis(sufficiency={"required_customers": 80, "reachable_customers": 120, "status": "enough", "basis": "Contribution model and registry count."})
    result, out = run(tmp_path, report(write_synthesis(tmp_path), [row]))
    assert result.returncode == 0, out


def test_refused_without_voc_pack(tmp_path):
    synthesis = write_synthesis(tmp_path)
    path = tmp_path / "hypotheses.json"
    path.write_text(json.dumps(report(synthesis)), encoding="utf-8")
    result = subprocess.run([sys.executable, str(SCRIPT), "--hypotheses", str(path), "--voc-synthesis", str(tmp_path / "missing.json")], capture_output=True, text=True)
    assert result.returncode == 2
    assert "reviewed customer needs" in result.stdout
