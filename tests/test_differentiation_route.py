"""Routing and documentation contract for the differentiation workflow."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import route_workflow  # noqa: E402

ROUTE = "differentiation-hypothesis-tournament"
SKILLS = ROOT / ".agents" / "skills"


@pytest.mark.parametrize("text", [
    "Run a differentiation tournament on this discovery run",
    "Generate differentiation hypotheses for dental practices",
    "Where is the differentiation white space in this market?",
])
def test_requests_reach_the_route(text):
    packet = route_workflow.route_request(text)
    assert packet["route_id"] == ROUTE
    assert packet["skill"] == "challenge-review"
    assert packet["mode"] == "differentiation"


def test_route_is_research_not_a_pain_gated_commitment():
    routes = {r["id"]: r for r in json.loads((ROOT / "config/workflow-routes.json").read_text())["routes"]}
    assert not routes[ROUTE].get("requires_pain_gate")
    catalog = json.loads((ROOT / "config/skill-catalog.json").read_text())["skills"]["challenge-review"]["modes"]["differentiation"]
    assert not catalog.get("strategy_stage_prerequisites")
    assert ".agents/skills/challenge-review/references/differentiation.md" in catalog["required_references"]
    assert "references/differentiation-needs.md" in catalog["required_references"]
    assert "references/differentiation-lookup.md" in catalog["required_references"]


def test_positioning_white_space_still_routes_to_landscape():
    assert route_workflow.route_request("Find the positioning white space for our competitors")["route_id"] == "competitive-landscape"


def test_protocol_separates_judge_from_falsifier_and_bans_confirmed():
    text = (SKILLS / "challenge-review/references/differentiation.md").read_text(encoding="utf-8")
    for marker in ("claim-falsifier", "validate_differentiation_hypotheses.py", "build_whitespace_matrix.py", "none_in_family", "survives_on_evidence", "basis"):
        assert marker in text, marker
    assert 'Never use the word "confirmed"' in text
    for marker in ("serves_modes", "excludes_modes", "sufficiency", "target_group"):
        assert marker in text, marker


def test_method_is_linked_directly_from_skills_that_use_it():
    for skill in ("challenge-review", "positioning-gtm", "idea-grill"):
        assert "differentiation-needs.md" in (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"), skill
    assert "differentiation-lookup.md" in (SKILLS / "challenge-review/SKILL.md").read_text(encoding="utf-8")


def test_shared_references_do_not_pull_the_method_in_indirectly():
    for path in ("references/strategic-positioning.md", "references/customer-voice.md", ".agents/skills/market-problem-discovery/references/workflow.md"):
        text = (ROOT / path).read_text(encoding="utf-8")
        assert "differentiation-needs" not in text and "differentiation-lookup" not in text, path
    exceptions = (ROOT / "tests/reference_depth_exceptions.json").read_text(encoding="utf-8")
    assert "differentiation-needs" not in exceptions and "differentiation-lookup" not in exceptions


def test_generators_get_only_their_section():
    text = (SKILLS / "challenge-review/references/differentiation.md").read_text(encoding="utf-8")
    assert "only its section" in text
    lookup = (ROOT / "references/differentiation-lookup.md").read_text(encoding="utf-8")
    for section in ("Economic", "Risk and anxiety", "Time and effort", "Capability and access", "Personal and social", "Behavioural lenses", "Test battery"):
        assert f"## {section}" in lookup, section
        assert section in text, section


def test_reference_shape_follows_authoring_guidance():
    core = (ROOT / "references/differentiation-needs.md").read_text(encoding="utf-8")
    lookup = (ROOT / "references/differentiation-lookup.md").read_text(encoding="utf-8")
    assert len(core.splitlines()) <= 100
    assert len(lookup.splitlines()) <= 100 or "## Contents" in lookup
    assert "Starting segment weights" not in core + lookup


def test_discovery_and_grill_name_the_matrix_and_optional_tournament():
    for skill in ("market-problem-discovery", "idea-grill"):
        text = (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8") + (SKILLS / skill / "references/workflow.md").read_text(encoding="utf-8")
        assert "--voc-synthesis" in text, skill
        assert ROUTE in text, skill


def test_needs_reference_keeps_the_honesty_limits():
    core = (ROOT / "references/differentiation-needs.md").read_text(encoding="utf-8")
    lookup = (ROOT / "references/differentiation-lookup.md").read_text(encoding="utf-8")
    for marker in ("Felt now", "hypotheses", "at least 30", "mention counts", "Enough, not everyone", "Decision modes"):
        assert marker in core, marker
    for marker in ("Ethical limit", "Confidence after buying", "Moral self-image", "No surprises", "signal to decode"):
        assert marker in lookup, marker
