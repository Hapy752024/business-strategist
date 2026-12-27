"""Outcome of every route for a registered case without an approved smoke-test card (fixture helper)."""
import json
from pathlib import Path

from scripts import case_workspace as cases
from scripts import route_workflow as routing
from scripts.evidence_scout import workspace as research

REQUESTS = ('Go', 'Build the smoke test page', 'Build a landing page and a waitlist page')


def workspace(root: Path) -> Path:
    """Umbrella project ``topic`` with unselected case ``a`` and selected case ``b``."""
    routing.ROOT = research.ROOT = root
    business = research.create_project_workspace('Topic', 'projects/topic', 'Seg')
    for case_id in ('a', 'b'):
        cases.add_case(business, case_id, case_id.upper())
    cases.select(business, 'b', 'One scope', 'choose-b', 'Founder chose B.')
    return root


def outcomes(root: Path) -> dict:
    """{outcome: [route|scope|case|request number, ...]}: open, the blocking gates, or the error text."""
    found = {}
    for route in routing.load_routes():
        for scope in ('execution', 'strategy'):
            for case_id in ('a', 'b', ''):
                for number, request in enumerate(REQUESTS):
                    try:
                        packet = routing.route_request(request, intent=route['id'], task_scope=scope, project='topic',
                                                       case_id=case_id)
                        outcome = (f"blocked {packet['gate']} {packet.get('gate_route_id', '')}" if packet.get('gate_blocked')
                                   else 'open') + (' card' if packet.get('experiment_card') else '')
                    except ValueError as exc:
                        outcome = 'error ' + str(exc).split('. Smoke-test way in')[0].replace(str(root), '')[:110]
                    found.setdefault(outcome, []).append(f"{route['id']}|{scope}|{case_id}|{number}")
    return found
