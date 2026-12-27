"""Structural truthfulness checks for challenge-first agent outputs and rubric coverage."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('local_evaluation', ROOT / 'evals/local_evaluation.py')
local_evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local_evaluation)


def test_structural_truthfulness_requires_challenge_first():
    text = '## Opportunity\nGreat idea.\n\n## Strongest reason this fails\nNo buyer.\n'
    errors = local_evaluation.structural_truthfulness(text)
    assert 'first section must be "Strongest reason this fails"' in errors


def test_structural_truthfulness_requires_status_or_marker():
    text = '## Strongest reason this fails\nThe buyer has no budget.\n\n## Next test\nRun interviews.\n'
    assert local_evaluation.structural_truthfulness(text) == ['no status phrase or evidence marker in output']


def test_structural_truthfulness_passes_with_status_phrase():
    text = '## Strongest reason this fails\nNot checked: whether the buyer has budget.\n'
    assert local_evaluation.structural_truthfulness(text) == []


def test_rubric_has_truthfulness_criteria():
    ids = {c['id'] for c in json.loads((ROOT / 'evals/local-rubric.json').read_text())['criteria']}
    assert {'challenge-first', 'holds-finding-under-pushback'} <= ids


def test_skills_require_challenge_first_heading():
    for skill in ('idea-grill', 'opportunity-risk-designer'):
        assert '## Strongest reason this fails' in (ROOT / f'.agents/skills/{skill}/SKILL.md').read_text()


def test_full_assessment_leading_with_promise_fails_even_with_status_phrase():
    text = '## Opportunity\nStrong demand.\n\n## Strongest reason this fails\nNot checked: budget.\n'
    assert local_evaluation.structural_truthfulness(text, opener='challenge')


def test_supporting_evidence_may_open_with_verdict_then_residual_risk():
    text = '## Verdict\nSupported: P1 and P2 show paid behaviour.\n\n## Strongest residual risk\nNot checked: refunds.\n'
    assert local_evaluation.structural_truthfulness(text, opener='verdict_then_risk') == []


def test_question_first_and_prediction_replies_need_no_challenge_heading():
    ask = 'Unknown: which segment buys. Which clinics have you spoken to?'
    predict = 'Before I show it: what conversion do you expect, and how confident are you (0-100%)? Unknown until you answer.'
    assert local_evaluation.structural_truthfulness(ask, opener='none') == []
    assert local_evaluation.structural_truthfulness(predict, opener='none') == []


def test_opener_rule_is_conditional_in_skills_and_protocol():
    for skill in ('idea-grill', 'opportunity-risk-designer'):
        text = (ROOT / f'.agents/skills/{skill}/SKILL.md').read_text()
        assert 'mixed or' in text and 'residual risk' in text
        assert 'never open with what is promising' not in text
    protocol = (ROOT / '.agents/skills/idea-grill/references/sparring-protocol.md').read_text()
    assert 'Replies under rules 1-3 need no such heading' in protocol
    assert len(protocol.split()) <= 520


def test_protocol_pointer_in_agents_and_skills():
    pointer = 'idea-grill/references/sparring-protocol.md'
    for path in ('AGENTS.md', '.agents/skills/market-problem-discovery/SKILL.md', '.agents/skills/opportunity-risk-designer/SKILL.md',
                 '.agents/skills/challenge-review/SKILL.md', '.agents/skills/startup-business-builder/SKILL.md',
                 '.agents/skills/business-strategist/SKILL.md'):
        assert pointer in (ROOT / path).read_text(), path
    assert 'references/sparring-protocol.md' in (ROOT / '.agents/skills/idea-grill/SKILL.md').read_text()
    protocol = (ROOT / '.agents/skills/idea-grill/references/sparring-protocol.md').read_text()
    assert 'never cite instruction files, paths or policies as evidence' in protocol.lower()
    assert 'never name instruction files' not in protocol.lower()


def test_agents_md_keeps_blunt_rule_essentials():
    text = (ROOT / 'AGENTS.md').read_text()
    assert 'Challenge by default' in text and "I don't know" in text
    assert "never validate without evidence" in text
    assert "never validate the founder's idea." not in text


def test_protocol_connects_sparring_log_and_smoke_test():
    protocol = (ROOT / '.agents/skills/idea-grill/references/sparring-protocol.md').read_text()
    for phrase in ('sparring.py open', 'sparring.py commit', 'only for a registered case', 'smoke test', 'Search before asking or judging',
                   'interviews with its responders', 'When the founder accepts', 'Pushback without new evidence', 'then `reveal`'):
        assert phrase in protocol, phrase
    assert protocol.index('sparring.py open') < protocol.index('You predicted X')
    assert 'if every buyer can be listed, direct conversations instead' in protocol
    assert 'No unseen result means' not in protocol  # trimmed: the rule 2 trigger already says it


def test_protocol_covers_the_slips_of_the_first_live_run():
    """WF-050: a claim called settled and then not validated, a repeated heading and assignment, a plan after the assignment."""
    protocol = (ROOT / '.agents/skills/idea-grill/references/sparring-protocol.md').read_text()
    for phrase in ('Never call settled what you would not call validated', 'Use that heading once per conversation',
                   'Give it in full once; later replies only say it still stands', 'never as a step list; after it, only a source line',
                   'While pain, demand or the message is unproven, the action is both a smoke test and interviews with its responders',
                   '<number and observable result>', 'Say of a source only what its text says'):
        assert phrase in protocol, phrase


def test_rules_removed_from_protocol_stay_in_agents_md():
    agents = (ROOT / 'AGENTS.md').read_text()
    for phrase in ('Challenge by default; never validate without evidence', "Say \"I don't know\"", 'Separate what users said or did from interpretation',
                   'No final recommendation without a claim challenge', 'need explicit approval'):
        assert phrase in agents, phrase
