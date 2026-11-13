"""Opportunity scores need a real rated sample; desk evidence can never supply one."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "evidence_scout"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from differentiation_fixtures import NEED, SYNTHESIS  # noqa: E402
from validate_customer_voc_synthesis import validate_need_ratings, validate_quality  # noqa: E402

SCHEMA = json.loads((ROOT / "schemas/customer-voc-synthesis.schema.json").read_text(encoding="utf-8"))
RATING = {"source": "survey", "n": 40, "importance": 8.0, "satisfaction": 3.0, "opportunity": 13.0, "sample_ref": "responses.csv"}


def with_need(**fields) -> dict:
    return {**SYNTHESIS, "customer_needs": [{**NEED, **fields}]}


def schema_errors(data: dict) -> list[str]:
    return [e.message for e in Draft202012Validator(SCHEMA).iter_errors(data)]


def test_classification_fields_are_accepted():
    assert schema_errors(with_need(importance_satisfaction=RATING)) == []


def test_unknown_need_family_and_unmetness_rejected():
    assert schema_errors(with_need(need_family="vibes"))
    assert schema_errors(with_need(unmetness_class="probably_unmet"))


def test_opportunity_without_ratings_is_rejected_by_schema():
    assert schema_errors(with_need(importance_satisfaction={"opportunity": 13.0}))
    assert schema_errors(with_need(importance_satisfaction={k: v for k, v in RATING.items() if k != "sample_ref"}))


def test_valid_rating_passes():
    assert validate_need_ratings(with_need(importance_satisfaction=RATING)) == []


def test_small_sample_may_record_ratings_but_not_opportunity():
    small = {**RATING, "n": 12}
    assert any("at least 30" in e for e in validate_need_ratings(with_need(importance_satisfaction=small)))
    no_score = {k: v for k, v in small.items() if k != "opportunity"}
    assert validate_need_ratings(with_need(importance_satisfaction=no_score)) == []


def test_opportunity_arithmetic_is_rechecked():
    assert any("does not match" in e for e in validate_need_ratings(with_need(importance_satisfaction={**RATING, "opportunity": 16.0})))


def test_overserved_gap_floors_at_zero():
    overserved = {**RATING, "importance": 3.0, "satisfaction": 8.0, "opportunity": 3.0}
    assert validate_need_ratings(with_need(importance_satisfaction=overserved)) == []


def test_group_scores_need_thirty_each_and_correct_arithmetic():
    good = {**RATING, "group": "delegator"}
    assert validate_need_ratings(with_need(importance_satisfaction_by_group=[good])) == []
    small = validate_need_ratings(with_need(importance_satisfaction_by_group=[{**good, "n": 12}]))
    assert any("delegator" in e and "at least 30" in e for e in small)
    wrong = validate_need_ratings(with_need(importance_satisfaction_by_group=[{**good, "opportunity": 9.0}]))
    assert any("does not match" in e for e in wrong)


def test_group_score_needs_a_group_label():
    assert schema_errors(with_need(importance_satisfaction_by_group=[RATING]))


def test_unknown_decision_mode_rejected():
    assert schema_errors(with_need(decision_modes=["impulsive"]))
    assert schema_errors(with_need(decision_modes=["delegator"])) == []


def test_quality_contract_applies_rating_rule_to_legacy_versions():
    bad = {**with_need(importance_satisfaction={**RATING, "n": 5}), "schema_version": 1}
    assert any("at least 30" in e for e in validate_quality(bad, {}, {}, {}))
