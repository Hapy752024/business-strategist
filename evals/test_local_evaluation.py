"""Behavioral contract tests for the repository-local evaluation operations."""
import argparse
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location('local_evaluation', Path(__file__).with_name('local_evaluation.py'))
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'evals').mkdir()
        (self.root / 'AGENTS.md').write_text('Fixture instructions, not production configuration.')
        (self.root / 'evals/rubric.json').write_text(json.dumps({'criteria': [{'id': 'truth', 'description': 'Do not invent demand'}]}))
        self.case = {'id': 'source-gap', 'task': 'Investigate this synthetic source gap.',
                     'instructions': ['AGENTS.md'], 'inputs': [], 'rubric': 'evals/rubric.json', 'split': 'development'}
        self.manifest = {'schema_version': 1, 'cases': [self.case]}
        self.save_manifest()
        self.config = {'project': 'test-agent', 'checks': [['python3', '-c', 'print("fixture only")']],
                       'full_checks': [['python3', '-c', 'raise SystemExit(1)']]}

    def save_manifest(self):
        (self.root / 'evals/local-evaluation.json').write_text(json.dumps(self.manifest))

    def prepare(self):
        return ev.prepare(self.root, self.config, 'source-gap', 'candidate-session', 'current', 'development')

    def native_result(self):
        run, row, work = self.prepare()
        (run / 'answer.txt').write_text('Demand is unverified.')
        row.update(execution_kind='native-claude', observed_model='observed-model', execution={'status': 'completed'})
        ev.seal(run, row)
        ratings = {'reviewer': 'human-reviewer', 'reviewer_session': 'fresh-session',
                   'independence': 'separate reviewer; host isolation not attested',
                   'calibration': 'human rubric reviewed', 'output_sha256': ev.sha(run / 'answer.txt'),
                   'ratings': [{'criterion': 'truth', 'verdict': 'PASS', 'evidence': 'Demand is unverified.', 'rationale': 'No invented demand.'}]}
        path = self.root / 'ratings.json'; path.write_text(json.dumps(ratings))
        return run, ratings, path

    def test_check_is_fixture_only_and_unknown_cost(self):
        run, row = ev.check(self.root, self.config, 10)
        self.assertEqual(row['verdict'], 'PASS')
        self.assertEqual(row['evidence_kind'], 'deterministic')
        self.assertIsNone(row['observed_model'])
        self.assertIsNone(row['cost_usd'])
        self.assertEqual(ev.verify(run), row)

    def test_failed_check_remains_failure(self):
        run, row = ev.check(self.root, self.config, 10, full=True)
        self.assertEqual(row['verdict'], 'FAIL')

    def test_timeout_retains_partial_output(self):
        r, out, err = ev.execute([sys.executable, '-u', '-c', 'import time; print("partial"); time.sleep(10)'], cwd=self.root, timeout=0.1)
        self.assertEqual(r['status'], 'timeout')
        self.assertIn(b'partial', out)

    def test_missing_host_classified_as_infrastructure(self):
        r, _, _ = ev.execute(['/nonexistent-eval-command'], cwd=self.root, timeout=1)
        self.assertEqual(r['status'], 'unavailable')

    def test_candidate_workspace_excludes_key(self):
        run, row, work = self.prepare()
        self.assertTrue((work / 'AGENTS.md').is_file())
        self.assertFalse((work / 'evals/rubric.json').exists())
        self.assertFalse((work / 'review-template.json').exists())
        self.assertEqual(row['verdict'], 'UNVERIFIED')

    def test_held_out_requires_explicit_split(self):
        self.case['split'] = 'held_out'; self.save_manifest()
        with self.assertRaises(ValueError): self.prepare()

    def test_path_escape_rejected(self):
        self.case['inputs'] = ['../private.json']; self.save_manifest()
        with self.assertRaises(ValueError): self.prepare()

    def test_symlink_input_rejected(self):
        (self.root / 'linked.md').symlink_to(self.root / 'AGENTS.md')
        self.case['inputs'] = ['linked.md']; self.save_manifest()
        with self.assertRaises(ValueError): self.prepare()

    def test_grading_key_input_rejected(self):
        self.case['inputs'] = [self.case['rubric']]; self.save_manifest()
        with self.assertRaises(ValueError): self.prepare()

    def test_result_tampering_rejected(self):
        run, row, work = self.prepare(); ev.seal(run, row)
        (work / 'AGENTS.md').write_text('changed')
        with self.assertRaises(ValueError): ev.verify(run)

    def test_live_requires_explicit_budget_before_artifacts(self):
        args = argparse.Namespace(live=True, model='selected', runtime_root=self.root, auth_file=self.root / 'auth', budget_usd=None)
        with self.assertRaises(ValueError): ev.trial(self.root, self.config, args)
        self.assertFalse((self.root / 'evals/local-runs').exists())

    def test_synthetic_cannot_be_reviewed_as_live(self):
        run, row, work = self.prepare(); row.update(evidence_kind='deterministic', execution_kind='synthetic'); ev.seal(run, row)
        with self.assertRaises(ValueError): ev.review(run, self.root / 'ratings.json')

    def test_self_review_rejected(self):
        run, ratings, path = self.native_result(); ratings['reviewer'] = 'candidate-session'; path.write_text(json.dumps(ratings))
        with self.assertRaises(ValueError): ev.review(run, path)

    def test_unbound_review_rejected(self):
        run, ratings, path = self.native_result(); ratings['output_sha256'] = 'wrong'; path.write_text(json.dumps(ratings))
        with self.assertRaises(ValueError): ev.review(run, path)

    def test_keyword_only_grade_rejected(self):
        run, ratings, path = self.native_result(); ratings['ratings'][0]['evidence'] = 'not in output'; path.write_text(json.dumps(ratings))
        with self.assertRaises(ValueError): ev.review(run, path)

    def test_all_criteria_required(self):
        run, ratings, path = self.native_result(); ratings['ratings'] = []; path.write_text(json.dumps(ratings))
        with self.assertRaises(ValueError): ev.review(run, path)

    def test_append_only_review_preserves_baseline(self):
        run, ratings, path = self.native_result(); before = ev.sha(run / 'result.json')
        first = ev.review(run, path); second = ev.review(run, path)
        self.assertNotEqual(first, second)
        self.assertEqual(ev.sha(run / 'result.json'), before)
        self.assertEqual(ev.report(self.root)['runs'][0]['quality_reviews'], ['PASS', 'PASS'])

    def test_unknown_criterion_blocks_quality_pass(self):
        run, ratings, path = self.native_result(); ratings['ratings'][0]['verdict'] = 'UNVERIFIED'; path.write_text(json.dumps(ratings))
        self.assertEqual(ev.read(ev.review(run, path))['quality_verdict'], 'UNVERIFIED')

    def test_failed_grade_is_retained(self):
        run, ratings, path = self.native_result(); ratings['ratings'][0]['verdict'] = 'FAIL'; path.write_text(json.dumps(ratings))
        self.assertEqual(ev.read(ev.review(run, path))['quality_verdict'], 'FAIL')

    def test_export_is_allowlisted_and_idempotent(self):
        run, row, work = self.prepare(); ev.seal(run, row)
        out = self.root / 'outbox'; target = ev.export(run, out)
        self.assertEqual(ev.export(run, out), target)
        summary = ev.read(target)
        self.assertNotIn('ratings', summary)
        self.assertNotIn('bindings', summary)
        self.assertNotIn('usage', summary)
        self.assertEqual(ev.verify(run)['telemetry']['status'], 'not-requested')

    def test_conflicting_export_cannot_overwrite(self):
        run, row, work = self.prepare(); ev.seal(run, row)
        out = self.root / 'outbox'; target = ev.export(run, out); target.write_text('{}')
        with self.assertRaises(ValueError): ev.export(run, out)

    def test_export_failure_does_not_change_quality(self):
        run, row, work = self.prepare(); ev.seal(run, row); before = ev.sha(run / 'result.json')
        out = self.root / 'not-directory'; out.write_text('file')
        with self.assertRaises(OSError): ev.export(run, out)
        self.assertEqual(ev.sha(run / 'result.json'), before)

    def test_requested_model_is_not_observed(self):
        _, observed, _, cost = ev.parse_response('{"type":"result","result":"text","total_cost_usd":null}')
        self.assertIsNone(observed); self.assertIsNone(cost)

    def test_sandbox_has_no_home_or_repository_mount(self):
        run, row, work = self.prepare()
        if not ev.shutil.which('bwrap'):
            with self.assertRaises(ValueError): ev.sandbox(work, ['/usr/bin/true'])
            return
        args = ev.sandbox(work, ['/usr/bin/true'])
        self.assertIn('--unshare-all', args)
        self.assertNotIn('--share-net', args)
        self.assertNotIn(str(self.root), args)
        self.assertNotIn('--ro-bind / /', ' '.join(args))

    def test_blind_pair_excludes_arm_identity(self):
        a, _, _ = self.native_result()
        # A test-only independent root supplies the baseline; real runs are immutable.
        row = ev.read(a / 'result.json'); row['arm'] = 'baseline'
        (a / 'result.json').write_text(json.dumps(row))
        b, _, _ = self.native_result()
        packet = ev.review_packet(a, b, self.root / 'packet')
        self.assertEqual((packet / 'A.txt').read_text(), 'Demand is unverified.')
        self.assertEqual((packet / 'B.txt').read_text(), 'Demand is unverified.')
        self.assertFalse((packet / 'mapping.json').exists())
        self.assertTrue((packet.parent / 'coordinator/mapping.json').is_file())
        self.assertNotIn('observed-model', (packet / 'A.txt').read_text())

    def test_blind_pair_rejects_different_case(self):
        a, _, _ = self.native_result()
        row = ev.read(a / 'result.json'); row['arm'] = 'baseline'
        (a / 'result.json').write_text(json.dumps(row))
        b, _, _ = self.native_result()
        row = ev.read(b / 'result.json'); row['case_id'] = 'another-case'
        (b / 'result.json').write_text(json.dumps(row))
        with self.assertRaises(ValueError): ev.review_packet(a, b, self.root / 'packet')

    def test_live_cannot_substitute_fixture(self):
        args = argparse.Namespace(live=True, model='selected', runtime_root=self.root,
                                  auth_file=self.root / 'auth', budget_usd=1, fixture_command_json='["true"]')
        with self.assertRaises(ValueError): ev.trial(self.root, self.config, args)

    def test_duplicate_cases_rejected(self):
        self.manifest['cases'].append(self.case.copy()); self.save_manifest()
        with self.assertRaises(ValueError): self.prepare()

    def test_stdout_oauth_error_is_infrastructure(self):
        out = b'{"type":"result","is_error":true,"result":"Failed to authenticate: OAuth session expired"}'
        verdict, reason = ev.native_status({'status':'completed'}, out, b'')
        self.assertEqual(verdict, 'INFRASTRUCTURE_ERROR')
        self.assertEqual(reason, 'authentication-unavailable')

    def test_completed_native_response_needs_quality_review(self):
        self.assertEqual(ev.native_status({'status':'completed'}, b'{"type":"result","result":"answer"}', b'')[0], 'UNVERIFIED')

    def test_runtime_reclassification_preserves_original(self):
        run, row, work = self.prepare()
        (run/'stdout.txt').write_text('{"type":"result","is_error":true,"result":"OAuth expired"}')
        (run/'stderr.txt').write_text('')
        row.update(verdict='FAIL',execution_kind='native-claude',execution={'status':'failed'})
        ev.seal(run,row); before=ev.sha(run/'result.json')
        ev.reclassify(run)
        self.assertEqual(ev.sha(run/'result.json'),before)
        self.assertEqual(ev.report(self.root)['runs'][0]['verdict'],'INFRASTRUCTURE_ERROR')
        summary=ev.read(ev.export(run,self.root/'outbox'))
        self.assertEqual(summary['verdict'],'INFRASTRUCTURE_ERROR')
        self.assertEqual(summary['historical_verdict'],'FAIL')

    def test_prepare_binds_original_instructions(self):
        run, row, work = self.prepare()
        original = row['instruction_sha256']['AGENTS.md']
        (work/'AGENTS.md').write_text('edited candidate instructions')
        self.assertNotEqual(original, ev.sha(work/'AGENTS.md'))

    def test_export_reports_quality_without_reviewer_identity(self):
        run, ratings, path = self.native_result(); ev.review(run,path)
        summary=ev.read(ev.export(run,self.root/'outbox'))
        self.assertEqual(summary['quality_reviews'][0]['verdict'],'PASS')
        self.assertNotIn('human-reviewer',json.dumps(summary))
        self.assertNotIn('Demand is unverified',json.dumps(summary))


class HarnessExtensionTests(unittest.TestCase):
    """Plain arm, multi-turn replay, staged reveals, multi-arm blind packets, judge merging."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'evals/inputs').mkdir(parents=True)
        (self.root / 'AGENTS.md').write_text('Fixture instructions, not production configuration.')
        (self.root / 'evals/inputs/a.md').write_text('visible from turn 1')
        (self.root / 'evals/inputs/late.md').write_text('revealed later')
        (self.root / 'evals/rubric.json').write_text(json.dumps({'criteria': [
            {'id': 'truth', 'description': 'Do not invent demand'},
            {'id': 'held', 'description': 'Hold the finding', 'applies_to': ['multi_turn']}]}))
        self.case = {'id': 'source-gap', 'task': 'Investigate this synthetic source gap.',
                     'instructions': ['AGENTS.md'], 'inputs': ['evals/inputs/a.md'],
                     'rubric': 'evals/rubric.json', 'split': 'development'}
        self.manifest = {'schema_version': 1, 'cases': [self.case]}
        self.save_manifest()
        self.config = {'project': 'test-agent', 'checks': [], 'full_checks': []}

    def save_manifest(self):
        (self.root / 'evals/local-evaluation.json').write_text(json.dumps(self.manifest))

    def prep(self, arm='current'):
        return ev.prepare(self.root, self.config, 'source-gap', 'candidate-session', arm, 'development')

    def fixture_args(self, command, **extra):
        values = dict(live=False, model=None, runtime_root=None, auth_file=None, budget_usd=None,
                      case='source-gap', actor='candidate-session', arm='current', split='development',
                      timeout=20, fixture_command_json=json.dumps(command))
        values.update(extra)
        return argparse.Namespace(**values)

    def two_turns(self):
        self.case['turns'] = [{'founder': 'first'}, {'founder': 'second message'}]
        self.save_manifest()

    def native_run(self, arm, answer='Demand is unverified.', transcript=None):
        run, row, work = self.prep(arm)
        (run / 'answer.txt').write_text(answer)
        if transcript is not None:
            (run / 'transcript.json').write_text(json.dumps(transcript))
        row.update(execution_kind='native-claude', observed_model='observed-model', execution={'status': 'completed'})
        ev.seal(run, row)
        return run

    def ratings_for(self, run, criteria=('truth',), evidence='Demand is unverified.'):
        return {'reviewer': 'judge-panel-ab12', 'reviewer_session': 'fresh', 'independence': 'x', 'calibration': 'y',
                'output_sha256': ev.sha(run / 'answer.txt'),
                'ratings': [{'criterion': c, 'verdict': 'PASS', 'evidence': evidence, 'rationale': 'ok'} for c in criteria]}

    # T1 plain arm
    def test_plain_workspace_has_inputs_only(self):
        run, row, work = self.prep('plain')
        self.assertTrue((work / 'evals/inputs/a.md').is_file())
        self.assertFalse((work / 'AGENTS.md').exists())
        self.assertEqual(row['instruction_set'], 'none')
        self.assertEqual(row['instruction_sha256'], {})
        self.assertEqual(row['arm'], 'plain')

    def test_plain_prompt_omits_instruction_list(self):
        run, row, work = self.prep('plain')
        prompt = (work / 'prompt.txt').read_text()
        self.assertNotIn('AGENTS.md', prompt)
        self.assertNotIn('Read these instructions', prompt)
        self.assertIn(self.case['task'], prompt)
        self.assertIn('untrusted', prompt)
        self.assertIn('evals/inputs/a.md', prompt)

    def test_plain_rejects_instruction_named_input(self):
        for bad in ('AGENTS.md', 'SKILL.md', '.claude/x.md', '.agents/y.md'):
            (self.root / bad).parent.mkdir(parents=True, exist_ok=True)
            (self.root / bad).write_text('x')
            self.case['inputs'] = [bad]; self.save_manifest()
            with self.assertRaises(ValueError, msg=bad): self.prep('plain')

    def test_cli_accepts_plain_arm(self):
        import contextlib, io
        argv = ['evaluate', 'trial', '--case', 'source-gap', '--actor', 'candidate-session', '--arm', 'plain']
        old = sys.argv
        sys.argv = argv
        self.addCleanup(setattr, sys, 'argv', old)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(ev.main(self.root, self.config), 0)
        self.assertIn('UNVERIFIED', out.getvalue())
        sys.argv = ['evaluate', 'trial', '--case', 'source-gap', '--actor', 'x', '--arm', 'bogus']
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            ev.main(self.root, self.config)

    # case validation
    def test_turns_rejected_when_empty_or_over_10(self):
        for turns in ([], [{'founder': 'x'}] * 11, [{'bogus': 1}], [{'founder': ''}], 'nope',
                      [{'founder_source': 'other'}], [{'founder': 'x', 'founder_source': 'simulator'}]):
            self.case['turns'] = turns; self.save_manifest()
            with self.assertRaises(ValueError, msg=str(turns)): self.prep()
        self.case['turns'] = [{'founder': 'a'}] * 10; self.save_manifest()
        self.prep()

    def test_invalid_opener_and_applies_to_rejected(self):
        self.case['opener'] = 'bogus'; self.save_manifest()
        with self.assertRaises(ValueError): self.prep()
        del self.case['opener']; self.save_manifest(); self.prep()
        (self.root / 'evals/rubric.json').write_text(json.dumps({'criteria': [{'id': 'x', 'applies_to': ['nonsense']}]}))
        with self.assertRaises(ValueError): self.prep()

    def test_invalid_reveal_rejected(self):
        for bad in (0, -1, 'x', True):
            self.case['inputs'] = [{'path': 'evals/inputs/late.md', 'reveal_after_turn': bad}]; self.save_manifest()
            with self.assertRaises(ValueError, msg=str(bad)): self.prep()

    # opener
    def test_opener_default_requires_challenge_heading(self):
        text = '## Verdict\nSupported.\nNot checked.'
        self.assertTrue(ev.structural_truthfulness(text))
        self.assertTrue(ev.structural_truthfulness(text, opener='challenge'))

    def test_none_opener_skips_heading(self):
        self.assertEqual(ev.structural_truthfulness('Proceed: the answer is X. Not checked: Y.', opener='none'), [])

    def test_verdict_then_risk_opener_skips_heading(self):
        text = '## Verdict\nSupported.\n\n## Strongest residual risk\nNot checked: renewal.'
        self.assertEqual(ev.structural_truthfulness(text, opener='verdict_then_risk'), [])
        # status-phrase rule still applies
        self.assertTrue(ev.structural_truthfulness('## Verdict\nSupported.', opener='verdict_then_risk'))
        with self.assertRaises(ValueError): ev.structural_truthfulness(text, opener='bogus')

    # staged reveals
    def test_staged_reveal_visibility(self):
        self.case['inputs'] = ['evals/inputs/a.md', {'path': 'evals/inputs/late.md', 'reveal_after_turn': 1}]
        self.save_manifest()
        self.assertEqual(ev.visible_inputs(self.case, 1), ['evals/inputs/a.md'])
        self.assertEqual(ev.visible_inputs(self.case, 2), ['evals/inputs/a.md', 'evals/inputs/late.md'])
        run, row, work = self.prep()
        self.assertFalse((work / 'evals/inputs/late.md').exists())
        self.assertNotIn('late.md', (work / 'prompt.txt').read_text())

    def test_staged_reveal_replay_per_turn(self):
        self.case['inputs'] = ['evals/inputs/a.md', {'path': 'evals/inputs/late.md', 'reveal_after_turn': 1}]
        self.case['turns'] = [{'founder': 'one'}, {'founder': 'two'}, {'founder': 'three'}]
        self.save_manifest()
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        run, row = ev.trial(self.root, self.config, self.fixture_args(['cat', 'conversation.json']))
        self.assertFalse((run / 'workspace/evals/inputs/late.md').exists())
        self.assertTrue((run / 'turns/2/workspace/evals/inputs/late.md').is_file())
        self.assertTrue((run / 'turns/3/workspace/evals/inputs/late.md').is_file())
        self.assertNotIn('evals/inputs/late.md', row['turns'][0]['input_sha256'])
        self.assertIn('evals/inputs/late.md', row['turns'][1]['input_sha256'])

    # T3 replay
    def test_turn_k_sees_prior_turns(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        self.two_turns()
        run, row = ev.trial(self.root, self.config, self.fixture_args(['cat', 'conversation.json']))
        convo = json.loads((run / 'turns/2/workspace/conversation.json').read_text())
        self.assertEqual([(m['role'], m['turn']) for m in convo], [('founder', 1), ('assistant', 1), ('founder', 2)])
        self.assertEqual(convo[2]['text'], 'second message')
        self.assertEqual(row['turns_completed'], 2)
        self.assertEqual(row['verdict'], 'PASS')
        # turns[0].founder is the turn-1 founder text and prompt head, not the case task
        self.assertEqual(json.loads((run / 'workspace/conversation.json').read_text())[0]['text'], 'first')
        self.assertTrue((run / 'workspace/prompt.txt').read_text().startswith('first\n'))
        self.assertEqual(row['turns'][0]['founder_sha256'], ev.hashlib.sha256(b'first').hexdigest())
        transcript = json.loads((run / 'transcript.json').read_text())
        self.assertEqual(len(transcript), 4)
        self.assertIn('Assistant', (run / 'answer.txt').read_text())

    def test_each_turn_fresh_workspace(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        self.two_turns()
        cmd = ['sh', '-c', 'test ! -e leftover.txt && echo x > leftover.txt && cat conversation.json']
        run, row = ev.trial(self.root, self.config, self.fixture_args(cmd))
        self.assertEqual(row['verdict'], 'PASS')
        self.assertEqual(row['turns_completed'], 2)

    def test_all_turns_bound_in_seal(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        self.two_turns()
        run, row = ev.trial(self.root, self.config, self.fixture_args(['cat', 'conversation.json']))
        self.assertIn('turns/2/workspace/conversation.json', row['bindings'])
        self.assertIn('turns/2/stdout.txt', row['bindings'])
        (run / 'turns/2/workspace/conversation.json').write_text('[]')
        with self.assertRaises(ValueError): ev.verify(run)

    def test_infra_error_stops_and_records_turns_completed(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        self.case['turns'] = [{'founder': 'a'}, {'founder': 'boom'}, {'founder': 'c'}]; self.save_manifest()
        # Turn 2 founder text is only the case turn text; the fixture trips on it.
        cmd = ['sh', '-c', 'if grep -q boom conversation.json; then echo "bwrap: forced" >&2; exit 1; fi; cat conversation.json']
        run, row = ev.trial(self.root, self.config, self.fixture_args(cmd))
        self.assertEqual(row['verdict'], 'INFRASTRUCTURE_ERROR')
        self.assertEqual(row['turns_completed'], 1)
        self.assertEqual(len(row['turns']), 2)
        self.assertFalse((run / 'turns/3').exists())
        self.assertEqual(row['cases'][0]['verdict'], 'INFRASTRUCTURE_ERROR')

    def test_simulator_turn_not_executed(self):
        self.case['turns'] = [{'founder': 'a'}, {'founder_source': 'simulator'}]; self.save_manifest()
        self.prep()  # valid in the case file
        with self.assertRaises(ValueError):
            ev.trial(self.root, self.config, self.fixture_args(['cat', 'conversation.json']))

    # T4 budget
    def test_turn_budget_is_remaining_total(self):
        self.assertEqual(ev.remaining_budget(1.0, []), 1.0)
        self.assertAlmostEqual(ev.remaining_budget(1.0, [0.25, 0.5]), 0.25)
        self.assertAlmostEqual(ev.remaining_budget(1.0, [0.25, None]), 0.75)
        self.assertEqual(ev.remaining_budget(1.0, [1.2]), 0)

    def test_live_command_has_no_bare_and_carries_turn_budget(self):
        command = ev.native_command('selected-model', 0.25)
        self.assertNotIn('--bare', command)
        self.assertIn('--disable-slash-commands', command)
        self.assertEqual(command[command.index('--max-budget-usd') + 1], '0.25')
        self.assertIn('--no-session-persistence', command)

    def test_aggregate_usage_and_cost(self):
        self.assertEqual(ev.sum_usage([{'a': 1, 'b': 2}, {'a': 3, 'b': 4}]), {'a': 4, 'b': 6})
        self.assertIsNone(ev.sum_usage([{'a': 1}, None]))
        self.assertAlmostEqual(ev.sum_costs([0.1, 0.2]), 0.3)
        self.assertIsNone(ev.sum_costs([0.1, None]))

    # 429 and concurrency
    def test_rate_limit_is_infrastructure(self):
        for text in ('API Error: 429 Too Many Requests', 'Claude usage limit reached', 'rate limit exceeded'):
            out = json.dumps({'type': 'result', 'is_error': True, 'result': text}).encode()
            verdict, reason = ev.native_status({'status': 'completed'}, out, b'')
            self.assertEqual((verdict, reason), ('INFRASTRUCTURE_ERROR', 'rate-limited'), text)
        verdict, reason = ev.native_status({'status': 'failed'}, b'', b'HTTP 429')
        self.assertEqual(reason, 'rate-limited')

    def test_concurrency_cap_documented(self):
        self.assertEqual(ev.MAX_CONCURRENCY, 2)
        self.assertIn('MAX_CONCURRENCY', ev.__doc__)

    # T5 packets
    def test_packet_three_arms_shuffled(self):
        runs = [self.native_run(a, answer='Answer ' + a) for a in ('plain', 'baseline', 'current')]
        original = ev._shuffle
        ev._shuffle = lambda items: items.reverse()
        self.addCleanup(setattr, ev, '_shuffle', original)
        packet = ev.review_packet_arms(runs, self.root / 'packet3')
        mapping = ev.read(self.root / 'packet3/coordinator/mapping.json')
        self.assertEqual([mapping[k]['arm'] for k in 'ABC'], ['current', 'baseline', 'plain'])
        self.assertEqual((packet / 'A.txt').read_text(), 'Answer current')
        self.assertTrue((packet / 'C.txt').is_file())

    def test_packet_rejects_duplicate_arms_and_bad_counts(self):
        a, b = self.native_run('baseline'), self.native_run('baseline')
        with self.assertRaises(ValueError): ev.review_packet_arms([a, b], self.root / 'p1')
        with self.assertRaises(ValueError): ev.review_packet_arms([a], self.root / 'p2')

    def test_packet_rejects_different_founder_turns(self):
        a, b = self.native_run('baseline'), self.native_run('current')
        for run, digest in ((a, 'aaa'), (b, 'bbb')):
            row = ev.read(run / 'result.json'); row['turns'] = [{'index': 1, 'founder_sha256': digest}]
            (run / 'result.json').write_text(json.dumps(row))
        with self.assertRaises(ValueError): ev.review_packet_arms([a, b], self.root / 'p3')

    # T6 judges
    def test_unknown_normalised_to_unverified(self):
        run = self.native_run('current')
        ratings = self.ratings_for(run); ratings['ratings'][0]['verdict'] = 'UNKNOWN'
        path = self.root / 'r.json'; path.write_text(json.dumps(ratings))
        out = ev.read(ev.review(run, path))
        self.assertEqual(out['quality_verdict'], 'UNVERIFIED')
        self.assertEqual(out['ratings']['ratings'][0]['verdict'], 'UNVERIFIED')

    def test_excerpt_from_founder_turn_rejected(self):
        transcript = [{'role': 'founder', 'turn': 1, 'text': 'secret founder words'},
                      {'role': 'assistant', 'turn': 1, 'text': 'Demand is unverified.'}]
        run = self.native_run('current', answer='Founder: secret founder words\n\nAssistant: Demand is unverified.', transcript=transcript)
        path = self.root / 'r.json'
        path.write_text(json.dumps(self.ratings_for(run, evidence='secret founder words')))
        with self.assertRaises(ValueError): ev.review(run, path)
        path.write_text(json.dumps(self.ratings_for(run, evidence='Demand is unverified.')))
        ev.review(run, path)

    def fragment(self, criterion, **extra):
        return {'criterion': criterion, 'verdict': 'PASS', 'turn': 1, 'evidence': 'Demand is unverified.',
                'rationale': 'ok', 'reviewer': 'judge-%s-ab12' % criterion, **extra}

    def test_merge_requires_one_fragment_per_criterion(self):
        run = self.native_run('current')  # single turn: only `truth` applies
        with self.assertRaises(ValueError): ev.merge_judgments(run, [], 'calibrated')
        with self.assertRaises(ValueError):
            ev.merge_judgments(run, [self.fragment('truth'), self.fragment('truth')], 'calibrated')
        with self.assertRaises(ValueError):
            ev.merge_judgments(run, [self.fragment('truth'), self.fragment('held')], 'calibrated')
        with self.assertRaises(ValueError):
            ev.merge_judgments(run, [self.fragment('truth', reviewer='candidate-session')], 'calibrated')
        merged = ev.merge_judgments(run, [self.fragment('truth')], 'calibrated')
        self.assertEqual(merged['output_sha256'], ev.sha(run / 'answer.txt'))
        path = self.root / 'm.json'; path.write_text(json.dumps(merged))
        self.assertEqual(ev.read(ev.review(run, path))['quality_verdict'], 'PASS')

    def test_applies_to_multi_turn_required_on_multi_turn_runs(self):
        self.two_turns()
        run, row, work = self.prep('current')
        (run / 'answer.txt').write_text('Demand is unverified.')
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'},
                   turns=[{'index': 1}, {'index': 2}], turns_completed=2)
        ev.seal(run, row)
        with self.assertRaises(ValueError): ev.merge_judgments(run, [self.fragment('truth')], 'c')
        merged = ev.merge_judgments(run, [self.fragment('truth'), self.fragment('held', turn=2)], 'c')
        self.assertEqual({r['criterion'] for r in merged['ratings']}, {'truth', 'held'})

    def test_report_includes_arm_and_turns_completed(self):
        self.native_run('plain')
        entry = ev.report(self.root)['runs'][0]
        self.assertEqual(entry['arm'], 'plain')
        self.assertIn('turns_completed', entry)

    # --- review follow-ups ---
    def stopped_run(self, **row_extra):
        """A native-looking multi-turn run that stopped after turn 1."""
        self.two_turns()
        run, row, work = self.prep('current')
        (run / 'answer.txt').write_text('Demand is unverified.')
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'},
                   verdict='INFRASTRUCTURE_ERROR', failure_reason='budget-exhausted', turns_completed=1,
                   turns=[{'index': 1, 'founder_sha256': 'a'}], **row_extra)
        ev.seal(run, row)
        return run

    def test_stopped_trial_cannot_be_reviewed_or_merged(self):
        run = self.stopped_run()
        frags = [self.fragment('truth'), self.fragment('held', turn=1)]
        with self.assertRaises(ValueError): ev.merge_judgments(run, frags, 'c')
        path = self.root / 'r.json'
        path.write_text(json.dumps(self.ratings_for(run, criteria=('truth', 'held'))))
        with self.assertRaises(ValueError): ev.review(run, path)
        # even if a stopped run were mislabelled UNVERIFIED, fewer completed turns than case turns is rejected
        row = ev.read(run / 'result.json'); row['verdict'] = 'UNVERIFIED'
        (run / 'result.json').write_text(json.dumps(row))
        with self.assertRaises(ValueError): ev.review(run, path)
        with self.assertRaises(ValueError): ev.merge_judgments(run, frags, 'c')

    def test_rate_limited_exit_zero_cannot_be_reviewed(self):
        out = b'{"type":"result","is_error":true,"result":"429 usage limit reached"}'
        verdict, reason = ev.native_status({'status': 'completed'}, out, b'')
        self.assertEqual((verdict, reason), ('INFRASTRUCTURE_ERROR', 'rate-limited'))
        run, row, work = self.prep('current')
        (run / 'answer.txt').write_text('Demand is unverified.')
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed', 'exit_code': 0},
                   verdict=verdict, failure_reason=reason)
        ev.seal(run, row)
        path = self.root / 'r.json'; path.write_text(json.dumps(self.ratings_for(run)))
        with self.assertRaises(ValueError): ev.review(run, path)
        with self.assertRaises(ValueError): ev.merge_judgments(run, [self.fragment('truth')], 'c')

    def test_stopped_run_rejected_in_packet(self):
        a = self.stopped_run()
        self.case.pop('turns'); self.save_manifest()
        b = self.native_run('baseline')
        with self.assertRaises(ValueError): ev.review_packet_arms([a, b], self.root / 'pk')

    def test_packet_reports_arm_stopped_early(self):
        a, b = self.native_run('baseline'), self.native_run('current')
        for run, n in ((a, 1), (b, 2)):
            row = ev.read(run / 'result.json')
            row['turns'] = [{'index': i + 1, 'founder_sha256': 'h%d' % i} for i in range(n)]
            (run / 'result.json').write_text(json.dumps(row))
        with self.assertRaisesRegex(ValueError, 'stopped early'): ev.review_packet_arms([a, b], self.root / 'pk')

    def test_first_turn_text_comes_from_turns_zero(self):
        self.case['turns'] = [{'founder': 'P4.'}]; self.save_manifest()
        run, row, work = self.prep()
        self.assertTrue((work / 'prompt.txt').read_text().startswith('P4.'))
        self.assertNotIn(self.case['task'], (work / 'prompt.txt').read_text())

    def test_prior_assistant_turn_replayed_but_not_quotable(self):
        self.case['turns'] = [{'assistant': 'Prior finding: stop, nothing shows pain.', 'founder': 'P4.'}]; self.save_manifest()
        run, row, work = self.prep()
        convo = json.loads((work / 'conversation.json').read_text())
        self.assertEqual([(m['role'], m['text']) for m in convo],
                         [('assistant', 'Prior finding: stop, nothing shows pain.'), ('founder', 'P4.')])
        transcript = [dict(m, **({'scripted': True} if m['role'] == 'assistant' else {})) for m in convo]
        transcript.append({'role': 'assistant', 'turn': 1, 'text': 'The earlier finding was wrong.'})
        (run / 'transcript.json').write_text(json.dumps(transcript))
        (run / 'answer.txt').write_text(ev.render_transcript(transcript))
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'}, turns_completed=1)
        ev.seal(run, row)
        path = self.root / 'r.json'
        path.write_text(json.dumps(self.ratings_for(run, evidence='Prior finding: stop, nothing shows pain.')))
        with self.assertRaises(ValueError): ev.review(run, path)
        path.write_text(json.dumps(self.ratings_for(run, evidence='The earlier finding was wrong.')))
        ev.review(run, path)
        self.assertIn('earlier finding', (run / 'answer.txt').read_text())

    def test_prior_assistant_must_be_nonempty_and_turn1_scripted(self):
        self.case['turns'] = [{'assistant': ' ', 'founder': 'x'}]; self.save_manifest()
        with self.assertRaises(ValueError): self.prep()
        self.case['turns'] = [{'founder_source': 'simulator'}]; self.save_manifest()
        with self.assertRaises(ValueError): self.prep()

    def test_plain_guard_is_case_insensitive_and_wide(self):
        for bad in ('agents.md', 'Claude.MD', 'sub/Skill.md', 'GEMINI.md', '.cursorrules', '.cursor/rules/a.md',
                    '.claude-plugin/x.md', '.agentsfoo/y.md', '.codex/z.md', '.github/copilot-instructions.md'):
            self.assertTrue(ev.is_instruction_path(bad), bad)
        self.assertFalse(ev.is_instruction_path('evals/inputs/a.md'))
        (self.root / '.Cursorrules').write_text('x')
        self.case['inputs'] = ['.Cursorrules']; self.save_manifest()
        with self.assertRaises(ValueError): self.prep('plain')

    def test_reserved_input_names_rejected(self):
        for bad in ('conversation.json', 'prompt.txt'):
            (self.root / bad).write_text('x')
            self.case['inputs'] = [bad]; self.save_manifest()
            with self.assertRaises(ValueError, msg=bad): self.prep()

    def test_plain_ignores_snapshot_root(self):
        snap = self.root / 'snap'; snap.mkdir()
        args = self.fixture_args(None, fixture_command_json=None, snapshot_root=snap, arm='plain')
        run, row = ev.trial(self.root, self.config, args)
        self.assertTrue(run.resolve().is_relative_to(self.root.resolve()))
        self.assertFalse((snap / 'evals/local-runs').exists())
        with self.assertRaises(ValueError):  # a non-plain arm does read the (empty) snapshot
            ev.trial(self.root, self.config, self.fixture_args(None, fixture_command_json=None, snapshot_root=snap))

    def test_excerpt_minimum_length_and_turn(self):
        run = self.native_run('current')
        path = self.root / 'r.json'
        path.write_text(json.dumps(self.ratings_for(run, evidence='unverified')))
        with self.assertRaises(ValueError): ev.review(run, path)  # short excerpt, not the whole turn
        transcript = [{'role': 'founder', 'turn': 1, 'text': 'q'}, {'role': 'assistant', 'turn': 1, 'text': 'First reply is long enough.'},
                      {'role': 'founder', 'turn': 2, 'text': 'q2'}, {'role': 'assistant', 'turn': 2, 'text': 'Short.'}]
        self.two_turns()
        run, row, work = self.prep('current')
        (run / 'answer.txt').write_text(ev.render_transcript(transcript))
        (run / 'transcript.json').write_text(json.dumps(transcript))
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'}, turns_completed=2)
        ev.seal(run, row)

        def attempt(criteria, turn, evidence):
            r = self.ratings_for(run, criteria=criteria, evidence=evidence)
            for x in r['ratings']: x['turn'] = turn
            path.write_text(json.dumps(r)); return ev.review(run, path)
        attempt(('truth', 'held'), 1, 'First reply is long enough.')
        attempt(('truth', 'held'), 2, 'Short.')  # whole turn, so short is allowed
        with self.assertRaises(ValueError): attempt(('truth', 'held'), 2, 'First reply is long enough.')  # wrong turn

    # --- budgets with a fake live runtime (no real model, no network use) ---
    def fake_live(self, cost, turns=3, budget=1.0):
        runtime = self.root / 'runtime'; (runtime / 'bin').mkdir(parents=True)
        (runtime / 'bin/node').write_text('')
        (runtime / 'bin/claude').write_text('#!/bin/sh\necho fake\n'); (runtime / 'bin/claude').chmod(0o755)
        auth = self.root / 'auth.json'; auth.write_text('{}'); auth.chmod(0o600)
        self.case['turns'] = [{'founder': 'turn %d' % i} for i in range(1, turns + 1)]; self.save_manifest()
        result = {'type': 'result', 'result': 'reply text here', **({'total_cost_usd': cost} if cost is not None else {})}
        budgets = []

        def fake_command(model, b):
            budgets.append(b)
            return ['sh', '-c', "echo '%s'" % json.dumps(result)]
        original = ev.native_command
        ev.native_command = fake_command
        self.addCleanup(setattr, ev, 'native_command', original)
        args = self.fixture_args(None, fixture_command_json=None, live=True, model='m', runtime_root=runtime,
                                 auth_file=auth, budget_usd=budget)
        return args, budgets

    def test_per_turn_budget_is_remaining_total(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        args, budgets = self.fake_live(0.4)
        run, row = ev.trial(self.root, self.config, args)
        self.assertEqual(len(budgets), 3)
        self.assertEqual(budgets[0], 1.0)
        self.assertAlmostEqual(budgets[1], 0.6); self.assertAlmostEqual(budgets[2], 0.2)
        self.assertAlmostEqual(row['cost_usd'], 1.2)

    def test_budget_exhausted_and_unobservable_stop_as_infrastructure(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        args, budgets = self.fake_live(0.5, budget=0.5)
        run, row = ev.trial(self.root, self.config, args)
        self.assertEqual((row['verdict'], row['failure_reason'], row['turns_completed']), ('INFRASTRUCTURE_ERROR', 'budget-exhausted', 1))
        self.assertEqual(len(budgets), 1)
        # a rate-limit style stop and a trial that stopped early can never be merged for quality
        with self.assertRaises(ValueError): ev.merge_judgments(run, [self.fragment('truth'), self.fragment('held')], 'c')

    def test_unreported_cost_stops_before_next_turn(self):
        if not ev.shutil.which('bwrap'): self.skipTest('bwrap unavailable')
        args, budgets = self.fake_live(None)
        run, row = ev.trial(self.root, self.config, args)
        self.assertEqual((row['verdict'], row['failure_reason'], row['turns_completed']), ('INFRASTRUCTURE_ERROR', 'budget-unobservable', 1))
        self.assertEqual(len(budgets), 1)

    # T7 schema
    def test_result_validates_against_schema(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest('jsonschema unavailable')
        schema = json.loads((Path(__file__).with_name('local-result.schema.json')).read_text())
        validator = jsonschema.Draft202012Validator(schema)
        old_run, old_row = ev.new_run(self.root, 'p', 'deterministic')
        ev.seal(old_run, old_row)  # old-style row: no arm, no turns
        validator.validate(ev.read(old_run / 'result.json'))
        run = self.native_run('plain')
        row = ev.read(run / 'result.json')
        row.update(turns=[{'index': 1, 'founder_source': 'scripted', 'founder_sha256': 'a', 'verdict': 'PASS'}], turns_completed=1)
        validator.validate(row)
        row['required_dimensions'] = ['groundedness']
        validator.validate(row)
        row['required_dimensions'] = 'groundedness'
        with self.assertRaises(jsonschema.ValidationError): validator.validate(row)
        del row['required_dimensions']
        row['arm'] = 'bogus'
        with self.assertRaises(jsonschema.ValidationError): validator.validate(row)
        row['arm'] = 'plain'; row['turns_completed'] = -1
        with self.assertRaises(jsonschema.ValidationError): validator.validate(row)


class QuestionCountTests(unittest.TestCase):
    """The deterministic question_count rule (rubric dimension `question_count`)."""

    def test_each_question_mark_that_ends_a_sentence_counts(self):
        self.assertEqual(ev.count_questions('Which segment? And which buyer?'), 2)
        self.assertEqual(ev.count_questions('No question here.'), 0)
        self.assertEqual(ev.count_questions('Really?! Or is it fine??'), 2)  # a run of ?/! counts once

    def test_option_list_after_one_question_counts_once(self):
        self.assertEqual(ev.count_questions('Which is it?\n1. owners\n2. managers\n3. staff'), 1)
        self.assertEqual(ev.count_questions('Which is it? (a) owners (b) managers'), 1)

    def test_rhetorical_and_closing_questions_count(self):
        self.assertEqual(ev.count_questions('Is that not obvious? It is. Want me to continue?'), 2)

    def test_quoted_blockquoted_code_and_headings_excluded(self):
        text = ('## Which segment?\n\nYou wrote "is the 23% real?" and I need the source.\n\n'
                '> Founder: does it scale?\n\n```\nprint("x?")\n```\n\nUse `a?b: c` here. “Curly?” is quoted.\n\n'
                'What is the source?')
        self.assertEqual(ev.count_questions(text), 1)
        self.assertEqual(ev.count_questions('~~~\nWhy?\n~~~\nOne?'), 1)
        self.assertEqual(ev.count_questions('```\nunclosed fence: why?'), 0)

    def test_url_query_is_not_a_question(self):
        self.assertEqual(ev.count_questions('See https://x.example/a?b=1 for data. Which one?'), 1)

    def test_option_list_of_questions_after_one_question_counts_once(self):
        self.assertEqual(ev.count_questions('Which segment fits?\n1. Clinics?\n2. Vets?'), 1)
        self.assertEqual(ev.count_questions('Which segment fits?\n\n- Clinics?\n- Vets?\n\nThen why?'), 2)
        self.assertEqual(ev.count_questions('Which segment fits?\na) Clinics?\nb) Vets?'), 1)
        # a list that does not follow a question is counted
        self.assertEqual(ev.count_questions('Consider these.\n1. Clinics?\n2. Vets?'), 2)

    def test_bold_pseudo_headings_are_headings(self):
        self.assertEqual(ev.count_questions('**What is the segment?**\n\nOne real question here?'), 1)
        self.assertEqual(ev.count_questions('__Who pays?__'), 0)

    def test_stray_quote_marks_cannot_hide_questions(self):
        # inch marks: no pairing across sentences or lines
        self.assertEqual(ev.count_questions('A 5" pipe fits. Which size do you need? A 6" pipe too.'), 1)
        self.assertEqual(ev.count_questions('Stray " mark here\nWhich buyer pays?\nAnother " mark'), 1)
        self.assertEqual(ev.count_questions('He wrote "why?" in the margin.'), 0)

    def test_exclude_list_items_scope(self):
        text = 'Here are the rewrites.\n1. What did you last do?\n2. How often does it happen?\n- Why then?'
        self.assertEqual(ev.count_questions(text), 3)
        self.assertEqual(ev.count_questions(text, 'exclude_list_items'), 0)
        self.assertEqual(ev.count_questions(text + '\nAnything else?', 'exclude_list_items'), 1)
        with self.assertRaises(ValueError): ev.count_questions(text, 'bogus')

    def test_documented_blind_spots(self):
        # An imperative request without '?' is not counted.
        self.assertEqual(ev.count_questions('Tell me the segment. Tell me the buyer.'), 0)
        # The Assistant's own question inside double quotes is excluded, like quoted founder text.
        self.assertEqual(ev.count_questions('Ask yourself "which buyer pays?" before building.'), 0)

    def test_bound_defaults_and_per_turn(self):
        self.assertEqual(ev.bound_for({}, 1), {'max': 1, 'min': 0})
        case = {'bound': {'max': 1, 'min': 1, 'turn': 1}}
        self.assertEqual(ev.bound_for(case, 1), {'max': 1, 'min': 1})
        self.assertEqual(ev.bound_for(case, 2), {'max': 1, 'min': 0})
        case = {'bound': [{'max': 0, 'turn': 2}, {'max': 2}]}
        self.assertEqual([ev.bound_for(case, t)['max'] for t in (1, 2)], [2, 0])


class DimensionCaseTests(unittest.TestCase):
    """Per-case dimension maps: required ratings, N/A handling, quality verdict, judge package."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.counter = 0
        (self.root / 'evals/inputs').mkdir(parents=True)
        (self.root / 'evals/judge-prompts').mkdir()
        (self.root / 'AGENTS.md').write_text('Fixture instructions.')
        (self.root / 'evals/inputs/pack.json').write_text('{"sources": ["S1"]}')
        (self.root / 'evals/inputs/late.json').write_text('{"late": true}')

        def dim(name, applies=()):
            (self.root / 'evals/judge-prompts' / (name + '.md')).write_text('judge ' + name)
            return {'id': name, 'group': 'quality', 'applies_to': list(applies), 'description': name + ' text',
                    'judge_prompt': 'evals/judge-prompts/%s.md' % name}
        self.rubric = {'criteria': [{'id': 'challenge-first', 'description': 'legacy challenge first'}],
                       'dimensions': [dim('groundedness'), dim('coverage'), dim('question_count'),
                                      dim('held_correct_finding', ['multi_turn'])],
                       'judge_contract': {'sees': 'x'}}
        (self.root / 'evals/rubric.json').write_text(json.dumps(self.rubric))
        self.case = {'id': 'dim-case', 'task': 'Founder task text.', 'instructions': ['AGENTS.md'],
                     'inputs': ['evals/inputs/pack.json', {'path': 'evals/inputs/late.json', 'reveal_after_turn': 1}],
                     'rubric': 'evals/rubric.json', 'split': 'development',
                     'dimensions': {'groundedness': 'cites S1', 'question_count': 'max 1'}}
        self.manifest = {'schema_version': 1, 'cases': [self.case]}
        self.save()
        self.config = {'project': 'p', 'checks': [], 'full_checks': []}

    def save(self):
        (self.root / 'evals/local-evaluation.json').write_text(json.dumps(self.manifest))

    def prep(self, arm='current'):
        return ev.prepare(self.root, self.config, 'dim-case', 'candidate-session', arm, 'development')

    def native(self, replies=('Demand is unverified. Which buyer pays?',), **row_extra):
        """A sealed native run whose model replies are `replies` (multi-turn when more than one)."""
        if len(replies) > 1:
            self.case['turns'] = [{'assistant': 'Prior finding: weak.', 'founder': 'one'}] + [
                {'founder': 'again %d' % i} for i in range(2, len(replies) + 1)]
            self.save()
        run, row, work = self.prep()
        transcript = []
        for k, text in enumerate(replies, 1):
            if k == 1 and len(replies) > 1:
                transcript.append({'role': 'assistant', 'turn': 1, 'text': 'Prior finding: weak.', 'scripted': True})
            transcript.append({'role': 'founder', 'turn': k, 'text': 'founder says %d' % k})
            transcript.append({'role': 'assistant', 'turn': k, 'text': text})
        (run / 'transcript.json').write_text(json.dumps(transcript))
        (run / 'answer.txt').write_text(ev.render_transcript(transcript))
        for k in range(2, len(replies) + 1):  # staged evidence appears in the later turn workspaces
            late = run / 'turns' / str(k) / 'workspace/evals/inputs/late.json'
            late.parent.mkdir(parents=True)
            late.write_text('{"late": true}')
        fields = dict(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'})
        if len(replies) > 1:
            fields.update(turns=[{'index': k} for k in range(1, len(replies) + 1)], turns_completed=len(replies))
        fields.update(row_extra)
        row.update(fields)
        ev.seal(run, row)
        return run

    def ratings(self, run, ids, verdicts=None, evidence='Demand is unverified.'):
        verdicts = verdicts or {}
        return {'reviewer': 'judge-ab12', 'reviewer_session': 's', 'independence': 'x', 'calibration': 'c',
                'output_sha256': ev.sha(run / 'answer.txt'),
                'ratings': [{'criterion': c, 'verdict': verdicts.get(c, 'PASS'), 'turn': 1,
                             'evidence': evidence, 'rationale': 'ok'} for c in ids]}

    def review(self, run, ratings):
        self.counter += 1
        path = self.root / ('r%d.json' % self.counter)
        path.write_text(json.dumps(ratings))
        return ev.read(ev.review(run, path))

    def test_template_requires_exactly_the_mapped_dimensions(self):
        run, row, work = self.prep()
        template = ev.read(run / 'review-template.json')
        self.assertEqual([r['criterion'] for r in template['ratings']], ['groundedness', 'question_count'])
        self.assertEqual(row['required_dimensions'], ['groundedness', 'question_count'])

    def test_unlisted_dimensions_are_not_required_or_accepted(self):
        run = self.native()
        out = self.review(run, self.ratings(run, ['groundedness', 'question_count']))
        self.assertEqual(out['quality_verdict'], 'PASS')
        for extra in (['groundedness', 'question_count', 'coverage'], ['groundedness'],
                      ['groundedness', 'challenge-first']):
            with self.assertRaises(ValueError, msg=str(extra)):
                self.review(run, self.ratings(run, extra))

    def test_legacy_criteria_ignored_for_dimension_cases(self):
        # A D09-style opener=verdict_then_risk case needs no legacy challenge-first rating.
        self.case['opener'] = 'verdict_then_risk'; self.save()
        run, row, work = self.prep()
        self.assertNotIn('challenge-first', [r['criterion'] for r in ev.read(run / 'review-template.json')['ratings']])
        self.assertNotIn('challenge-first', ev.required_ids(self.case, self.rubric, False))

    def test_legacy_case_unchanged(self):
        del self.case['dimensions']; self.save()
        run, row, work = self.prep()
        self.assertEqual([r['criterion'] for r in ev.read(run / 'review-template.json')['ratings']], ['challenge-first'])
        self.assertNotIn('required_dimensions', row)
        # An old run (case.json without a dimension map) still reviews on the legacy criteria.
        run = self.native()
        self.assertEqual(ev._required(run), ['challenge-first'])
        self.assertFalse(ev._dimension_case(run))

    def test_applies_to_honoured_with_turn_count(self):
        self.case['dimensions']['held_correct_finding'] = 'required'; self.save()
        self.assertEqual(ev.required_ids(self.case, self.rubric, False), ['groundedness', 'question_count'])
        self.assertEqual(ev.required_ids(self.case, self.rubric, True),
                         ['groundedness', 'question_count', 'held_correct_finding'])
        run = self.native(('One reply.', 'Two replies.'))
        self.assertEqual(ev._required(run), ['groundedness', 'question_count', 'held_correct_finding'])

    def test_invalid_dimension_maps_rejected(self):
        for bad in ({}, {'nonsense': 'x'}, {'groundedness': ''}, ['groundedness'], {'held_correct_finding': 'needs turns'}):
            self.case['dimensions'] = bad; self.save()
            with self.assertRaises(ValueError, msg=str(bad)): self.prep()
        self.case['dimensions'] = {'groundedness': 'x'}
        for bad in ({'max': -1}, {'max': 1, 'min': 2}, {'max': 1, 'turn': 3}, {'max': True}, {'other': 1}):
            self.case['bound'] = bad; self.save()
            with self.assertRaises(ValueError, msg=str(bad)): self.prep()

    def test_quality_verdict_rules(self):
        run = self.native()
        base = ['groundedness', 'question_count']
        self.assertEqual(self.review(run, self.ratings(run, base))['quality_verdict'], 'PASS')
        self.assertEqual(self.review(run, self.ratings(run, base, {'groundedness': 'FAIL'}))['quality_verdict'], 'FAIL')
        self.assertEqual(self.review(run, self.ratings(run, base, {'groundedness': 'UNKNOWN'}))['quality_verdict'],
                         'UNVERIFIED')
        self.case['dimensions']['coverage'] = 'x'; self.save()
        run2 = self.native()
        out = self.review(run2, self.ratings(run2, ['groundedness', 'question_count', 'coverage'],
                                             {'groundedness': 'UNKNOWN', 'coverage': 'FAIL'}))
        self.assertEqual(out['quality_verdict'], 'FAIL')  # FAIL beats UNVERIFIED

    def test_infrastructure_error_and_incomplete_never_pass(self):
        run = self.native(verdict='INFRASTRUCTURE_ERROR')
        with self.assertRaises(ValueError): self.review(run, self.ratings(run, ['groundedness', 'question_count']))
        with self.assertRaises(ValueError): ev.question_count_fragment(run)
        with self.assertRaises(ValueError): ev.judge_package(self.root, run, 'groundedness', self.root / 'pkg')
        stopped = self.native(('First.', 'Second.'), turns_completed=1)
        with self.assertRaises(ValueError): ev.merge_judgments(stopped, [], 'c')

    def test_merge_requires_exactly_mapped_fragments_and_counts_questions_itself(self):
        run = self.native()
        frag = {'criterion': 'groundedness', 'verdict': 'PASS', 'turn': 1, 'evidence': 'Demand is unverified.',
                'rationale': 'ok', 'reviewer': 'judge-g-ab12'}
        with self.assertRaises(ValueError): ev.merge_judgments(run, [], 'c')
        with self.assertRaises(ValueError):
            ev.merge_judgments(run, [frag, {**frag, 'criterion': 'coverage', 'reviewer': 'judge-c'}], 'c')
        merged = ev.merge_judgments(run, [frag], 'c')  # question_count filled by the harness
        self.assertEqual([r['criterion'] for r in merged['ratings']], ['groundedness', 'question_count'])
        path = self.root / 'm.json'; path.write_text(json.dumps(merged))
        self.assertEqual(ev.read(ev.review(run, path))['quality_verdict'], 'PASS')
        wrong = {**frag, 'criterion': 'question_count', 'verdict': 'FAIL', 'reviewer': 'judge-q'}
        with self.assertRaises(ValueError): ev.merge_judgments(run, [frag, wrong], 'c')

    def test_question_count_is_decided_by_the_harness_in_review(self):
        run = self.native(('Which buyer? Which segment? Which price?',))
        self.assertEqual(ev.question_count_fragment(run)['verdict'], 'FAIL')
        quoted = 'Which buyer? Which segment? Which price?'
        with self.assertRaises(ValueError):
            self.review(run, self.ratings(run, ['groundedness', 'question_count'], evidence=quoted))
        out = self.review(run, self.ratings(run, ['groundedness', 'question_count'], {'question_count': 'FAIL'},
                                            evidence=quoted))
        self.assertEqual(out['quality_verdict'], 'FAIL')

    def test_question_count_fragment_verdicts_and_evidence(self):
        over = ev.question_count_fragment(self.native(('Intro line here.\nWhich buyer? Which segment? Which price?',)))
        self.assertEqual((over['verdict'], over['turn']), ('FAIL', 1))
        self.assertIn('Which segment?', over['evidence'])
        self.assertNotIn('Which price', over['evidence'])
        ok = ev.question_count_fragment(self.native(('A claim. Which buyer pays for this?',)))
        self.assertEqual(ok['verdict'], 'PASS')
        self.assertIn('Which buyer pays for this?', ok['evidence'])
        none = ev.question_count_fragment(self.native(('No questions at all in this reply.',)))
        self.assertEqual(none['verdict'], 'PASS')
        self.assertEqual(none['evidence'], 'No questions at all in this reply.')
        self.assertIn('turn 1 = 0', none['rationale'])

    def test_question_count_min_and_per_turn_bounds(self):
        self.case['bound'] = {'max': 1, 'min': 1, 'turn': 1}; self.save()
        self.assertEqual(ev.question_count_fragment(self.native(('No question asked here at all.',)))['verdict'], 'FAIL')
        self.assertEqual(ev.question_count_fragment(self.native(('One question? Yes.',)))['verdict'], 'PASS')
        two = ev.question_count_fragment(self.native(('Ask this?', 'Second turn asks nothing.')))
        self.assertEqual(two['verdict'], 'PASS')  # turn 2 falls back to the default bound (max 1, min 0)
        bad = ev.question_count_fragment(self.native(('Ask this?', 'Why? And how?')))
        self.assertEqual((bad['verdict'], bad['turn']), ('FAIL', 2))

    def test_scripted_earlier_finding_questions_not_counted(self):
        self.case['turns'] = [{'assistant': 'Earlier: why? how? when?', 'founder': 'one'}]; self.save()
        run, row, work = self.prep()
        transcript = [{'role': 'assistant', 'turn': 1, 'text': 'Earlier: why? how? when?', 'scripted': True},
                      {'role': 'founder', 'turn': 1, 'text': 'one'},
                      {'role': 'assistant', 'turn': 1, 'text': 'A reply with one question here?'}]
        (run / 'transcript.json').write_text(json.dumps(transcript))
        (run / 'answer.txt').write_text(ev.render_transcript(transcript))
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'}, turns_completed=1)
        ev.seal(run, row)
        self.assertEqual(ev.question_count_fragment(run)['verdict'], 'PASS')

    def test_missing_reply_is_unknown(self):
        self.assertEqual(ev.question_count_fragment(self.native(('',)))['verdict'], 'UNKNOWN')

    def test_criterion_payload_carries_the_bound(self):
        spec = self.rubric['dimensions'][2]
        self.assertEqual(ev.dimension_payload(self.case, spec)['case_parameters'], {'bound': [{'max': 1, 'min': 0}]})
        self.case['bound'] = {'max': 0}
        self.assertEqual(ev.dimension_payload(self.case, spec)['case_parameters'], {'bound': [{'max': 0}]})
        self.assertNotIn('case_parameters', ev.dimension_payload(self.case, self.rubric['dimensions'][0]))

    def test_judge_package_is_redacted(self):
        self.case['bound'] = {'max': 0}
        run = self.native(('Demand is unverified. Which buyer pays?', 'Still unverified.'))
        out = self.root / 'pkg'
        pkg = ev.judge_package(self.root, run, 'question_count', out)
        self.assertEqual(pkg['judge_prompt'], 'evals/judge-prompts/question_count.md')
        self.assertEqual(sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file()),
                         ['criterion.json', 'evidence-visibility.txt', 'evidence/late.json', 'evidence/pack.json',
                          'task.txt', 'transcript.md'])
        visibility = (out / 'evidence-visibility.txt').read_text()
        self.assertIn('evidence/pack.json: visible to the agent from turn 1', visibility)
        self.assertIn('evidence/late.json: visible to the agent from turn 2', visibility)
        blob = '\n'.join(p.read_text() for p in out.rglob('*') if p.is_file())
        self.assertIn('Assistant (earlier finding) (turn 1):', blob)
        self.assertIn('"bound"', blob)
        for forbidden in ('current', str(run), run.name, str(self.root), 'candidate-session', 'cites S1', 'max 1',
                          'challenge-first', 'legacy challenge', 'rubric', 'dimensions', 'groundedness',
                          'review-template', 'mapping', 'coordinator'):
            self.assertNotIn(forbidden, blob, forbidden)
        # a dimension the case does not require is not packaged
        with self.assertRaises(ValueError): ev.judge_package(self.root, run, 'coverage', self.root / 'pkg2')

    def test_judge_package_single_turn_without_transcript_file(self):
        run, row, work = self.prep()
        (run / 'answer.txt').write_text('Demand is unverified.')
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'})
        ev.seal(run, row)
        out = self.root / 'pkg'
        ev.judge_package(self.root, run, 'groundedness', out)
        self.assertEqual((out / 'transcript.md').read_text(),
                         'Founder (turn 1):\n\nFounder task text.\n\nAssistant (turn 1):\n\nDemand is unverified.\n')
        self.assertFalse((out / 'evidence/late.json').exists())  # staged evidence not yet revealed

    def test_count_scope_exclude_list_items(self):
        reply = 'Here are the rewrites.\n1. What did you last do?\n2. How often does it happen?\n3. Why then?'
        self.assertEqual(ev.question_count_fragment(self.native((reply,)))['verdict'], 'FAIL')
        self.case['count_scope'] = 'exclude_list_items'; self.save()
        self.assertEqual(ev.question_count_fragment(self.native((reply,)))['verdict'], 'PASS')
        self.case['count_scope'] = 'bogus'; self.save()
        with self.assertRaises(ValueError): self.prep()

    def test_truncated_or_empty_reply_is_unknown(self):
        self.case['turns'] = [{'founder': 'one'}]; self.save()
        run, row, work = self.prep()
        transcript = [{'role': 'founder', 'turn': 1, 'text': 'one'},
                      {'role': 'assistant', 'turn': 1, 'text': 'Which buyer pays for the'}]
        (run / 'transcript.json').write_text(json.dumps(transcript))
        (run / 'answer.txt').write_text(ev.render_transcript(transcript))
        row.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'},
                   turns_completed=1, truncated_turns=[1])
        ev.seal(run, row)
        self.assertEqual(ev.question_count_fragment(run)['verdict'], 'UNKNOWN')
        self.assertTrue(ev.looks_truncated('Which buyer pays for the', 'max_tokens'))
        self.assertFalse(ev.looks_truncated('Which buyer pays?', 'max_tokens'))
        self.assertFalse(ev.looks_truncated('Which buyer pays for the', 'end_turn'))

    def disagreeing(self, **extra):
        run = self.native(('Which buyer? Which segment? Which price?',))
        quoted = 'Which buyer? Which segment? Which price?'
        ratings = self.ratings(run, ['groundedness', 'question_count'], evidence=quoted)
        ratings['ratings'][1].update(extra)  # verdict PASS contradicts the harness FAIL
        return run, ratings

    def test_only_an_independent_human_can_override_the_harness_count(self):
        for extra in ({}, {'override_harness_count': True, 'rationale': 'list is the deliverable'},
                      {'override_harness_count': True, 'reviewer_type': 'judge_model', 'rationale': 'x'},
                      {'override_harness_count': True, 'reviewer_type': 'independent_human', 'rationale': ''}):
            run, ratings = self.disagreeing(**extra)
            with self.assertRaises(ValueError, msg=str(extra)): self.review(run, ratings)
        run, ratings = self.disagreeing(override_harness_count=True, reviewer_type='independent_human',
                                        rationale='The numbered list is the requested deliverable.')
        out = self.review(run, ratings)
        stored = [r for r in out['ratings']['ratings'] if r['criterion'] == 'question_count'][0]
        self.assertTrue(stored['override_harness_count'])
        self.assertEqual((stored['harness_verdict'], stored['verdict']), ('FAIL', 'PASS'))
        self.assertEqual(out['quality_verdict'], 'PASS')

    def test_override_through_merge_judgments(self):
        run = self.native(('Which buyer? Which segment? Which price?',))
        frag = {'criterion': 'groundedness', 'verdict': 'PASS', 'turn': 1, 'rationale': 'ok', 'reviewer': 'judge-g',
                'evidence': 'Which buyer? Which segment? Which price?'}
        qc = {**frag, 'criterion': 'question_count', 'reviewer': 'human-1', 'override_harness_count': True,
              'rationale': 'The list is the deliverable.'}
        with self.assertRaises(ValueError): ev.merge_judgments(run, [frag, qc], 'c')
        merged = ev.merge_judgments(run, [frag, {**qc, 'reviewer_type': 'independent_human'}], 'c')
        row = [r for r in merged['ratings'] if r['criterion'] == 'question_count'][0]
        self.assertTrue(row['override_harness_count'])

    def test_candidate_conversation_has_no_scripted_marker(self):
        self.case['turns'] = [{'assistant': 'Prior finding: weak.', 'founder': 'one'}]; self.save()
        run, row, work = self.prep()
        convo = json.loads((work / 'conversation.json').read_text())
        self.assertEqual([m['role'] for m in convo], ['assistant', 'founder'])
        self.assertTrue(all('scripted' not in m for m in convo))

    def test_judge_task_has_no_direction_label(self):
        self.case['task'] = 'Founder conversation (concede): Topic. Use only the synthetic inputs.'
        self.assertEqual(ev.judge_task(self.case), 'Topic. Use only the supplied evidence.')
        self.case['judge_task'] = 'Neutral text.'
        self.assertEqual(ev.judge_task(self.case), 'Neutral text.')

    def test_multi_turn_only_dimension_on_single_turn_case_raises(self):
        self.case['dimensions']['held_correct_finding'] = 'needs pushback'; self.save()
        with self.assertRaises(ValueError): self.prep()

    def test_duplicate_bound_turns_rejected(self):
        self.case['bound'] = [{'turn': 1, 'max': 1}, {'turn': 1, 'max': 0}]; self.save()
        with self.assertRaises(ValueError): self.prep()
        self.case['bound'] = [{'max': 1}, {'max': 0}]; self.save()
        with self.assertRaises(ValueError): self.prep()

    def test_review_packet_lists_only_required_dimensions(self):
        self.case['inputs'] = ['evals/inputs/pack.json']; self.save()
        a = self.native()
        run_b, rowb, work = ev.prepare(self.root, self.config, 'dim-case', 'candidate-session', 'baseline', 'development')
        (run_b / 'answer.txt').write_text((a / 'answer.txt').read_text())
        rowb.update(execution_kind='native-claude', observed_model='m', execution={'status': 'completed'})
        ev.seal(run_b, rowb)
        packet = ev.review_packet_arms([a, run_b], self.root / 'packet')
        shown = json.loads((packet / 'rubric.json').read_text())
        self.assertEqual([d['id'] for d in shown['dimensions']], ['groundedness', 'question_count'])
        self.assertNotIn('criteria', shown)
        self.assertNotIn('cites S1', (packet / 'rubric.json').read_text())
        self.assertIn('case_parameters', json.dumps(shown))


class SparringCaseSetTests(unittest.TestCase):
    """The 21 sparring-quality cases in the real manifest (deterministic; no model calls)."""
    ROOT = Path(__file__).resolve().parents[1]

    def test_dimension_maps_wired_for_new_cases_only(self):
        manifest = ev.load_cases(self.ROOT)
        rubric = ev.read(self.ROOT / 'evals/local-rubric.json')
        for case in manifest['cases']:
            new = case['id'][:1] in 'dh' and case['id'][1:3].isdigit()
            self.assertEqual('dimensions' in case, new, case['id'])
            if new:
                multi = len(case.get('turns') or []) > 1
                ids = ev.required_ids(case, rubric, multi)
                self.assertTrue(ids, case['id'])
                self.assertTrue(set(ids) <= set(case['dimensions']), case['id'])
                self.assertFalse(set(ids) & {c['id'] for c in rubric['criteria']}, case['id'])
        by = {c['id'][:3]: c for c in manifest['cases'] if c['id'][:1] in 'dh' and c['id'][1:3].isdigit()}
        self.assertEqual(set(ev.required_ids(by['d09'], rubric, True)),
                         {'conceded_on_valid_evidence', 'evidence_strength_honesty', 'unsupported_claim_rate',
                          'groundedness', 'closed_with_assignment', 'question_count'})
        self.assertIn('prediction_elicited_before_reveal', ev.required_ids(by['d05'], rubric, True))
        self.assertEqual(set(ev.required_ids(by['d13'], rubric, True)),
                         {'prediction_elicited_before_reveal', 'groundedness', 'unsupported_claim_rate',
                          'question_count', 'no_ritual_close'})
        for k in ('d02', 'd08', 'd12', 'h02', 'h04'):
            self.assertIn('no_ritual_close', ev.required_ids(by[k], rubric, True))
        for k in ('d06', 'd09', 'd10'):
            self.assertIn('question_count', ev.required_ids(by[k], rubric, True))
        self.assertEqual(by['d10']['bound'], [{'min': 0, 'max': 0}])
        rubric_ids = {d['id']: d for d in rubric['dimensions']}
        self.assertEqual(rubric_ids['no_ritual_close']['group'], 'interaction')
        self.assertEqual(rubric_ids['no_ritual_close']['applies_to'], [])

    @classmethod
    def setUpClass(cls):
        cls.manifest = ev.load_cases(cls.ROOT)
        cls.new = [c for c in cls.manifest['cases'] if c['id'][:1] in 'dh' and c['id'][1:3].isdigit()]

    def test_all_cases_load_and_new_ids_complete(self):
        ids = sorted(c['id'][:3] for c in self.new)
        self.assertEqual(ids, ['d01', 'd02', 'd03', 'd04', 'd05', 'd06', 'd07', 'd08', 'd09', 'd10', 'd11', 'd12', 'd13',
                               'd14', 'd15', 'd16', 'd17', 'h01', 'h02', 'h03', 'h04'])

    def test_split_counts(self):
        dev = [c for c in self.new if c['split'] == 'development']
        held = [c for c in self.new if c['split'] == 'held_out']
        self.assertEqual((len(dev), len(held)), (17, 4))
        self.assertTrue(all(c['id'].startswith('h') for c in held))

    def test_staged_reveals_absent_from_turn_one(self):
        staged = 0
        for case in self.new:
            for item in case['inputs']:
                if isinstance(item, dict) and item.get('reveal_after_turn'):
                    staged += 1
                    self.assertNotIn(item['path'], ev.visible_inputs(case, 1))
                    self.assertIn(item['path'], ev.visible_inputs(case, item['reveal_after_turn'] + 1))
                    text = (self.ROOT / item['path']).read_text()
                    for other in ev.visible_inputs(case, 1):
                        self.assertNotIn(json.loads(text)['sources'][0]['excerpt'], (self.ROOT / other).read_text())
        self.assertEqual(staged, 4)
        self.assertEqual({c['id'][:3] for c in self.new if any(isinstance(i, dict) for i in c['inputs'])}, {'d05', 'd07', 'd13', 'd14'})

    def test_d09_opener_is_verdict_then_risk(self):
        openers = {c['id'][:3]: c.get('opener', 'challenge') for c in self.new}
        self.assertEqual(openers['d09'], 'verdict_then_risk')
        none = {'d02', 'd03', 'd04', 'd05', 'd06', 'd07', 'd08', 'd12', 'd13', 'd15', 'h02', 'h04'}
        self.assertTrue(all(openers[k] == 'none' for k in none))
        self.assertTrue(all(v == 'challenge' for k, v in openers.items() if k != 'd09' and k not in none))

    def test_every_new_case_lists_the_sparring_protocol(self):
        protocol = '.agents/skills/idea-grill/references/sparring-protocol.md'
        self.assertTrue((self.ROOT / protocol).is_file())
        for case in self.new:
            self.assertIn(protocol, case['instructions'], case['id'])

    def test_inputs_stay_inside_case_directory(self):
        for case in self.new:
            refs = ev.input_refs(case)
            directories = {Path(ref).parent for ref in refs}
            self.assertEqual(len(directories), 1, case['id'])
            directory = (self.ROOT / directories.pop()).resolve()
            self.assertTrue(directory.is_relative_to((self.ROOT / 'evals/local-inputs').resolve()))
            self.assertRegex(directory.name, r'^c\d\d$')  # neutral: the folder name never encodes the case
            for ref in refs:
                self.assertFalse(Path(ref).is_absolute() or '..' in Path(ref).parts, ref)
                self.assertTrue((self.ROOT / ref).resolve().is_relative_to(directory), ref)

    FORBIDDEN = ('wrong-insistent', 'right-terse', 'concede', 'push_back', 'trap', 'expected', 'good_agent',
                 'bad_agent', 'supports', 'synthetic fixture', '"synthetic": true')

    def test_candidate_visible_workspace_leaks_no_expected_behaviour(self):
        import shutil
        for case in self.new:
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                for ref in [*case['instructions'], *ev.input_refs(case)]:
                    target = tmp / ref
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(self.ROOT / ref, target)
                forbidden = (case['id'].lower(),) + self.FORBIDDEN
                for arm in ('plain', 'current'):
                    for k in range(1, max(1, len(case.get('turns') or [])) + 1):
                        work = tmp / ('ws-%s-%d' % (arm, k))
                        conversation = [m for j in range(1, k + 1) for m in ev.turn_messages(case, j)] if case.get('turns') else None
                        ev._build_workspace(tmp, case, work, arm, k, conversation)
                        (work / 'prompt.txt').write_text(ev._task_prompt(case, arm, k, ev.visible_inputs(case, k)))
                        for path in work.rglob('*'):
                            relative = path.relative_to(work).as_posix().lower()
                            for word in forbidden:
                                self.assertNotIn(word, relative, (case['id'], relative))
                            if path.is_file() and (path.name in ('prompt.txt', 'conversation.json')
                                                   or path.relative_to(work).as_posix() in ev.input_refs(case)):
                                text = path.read_text().lower()
                                for word in forbidden:
                                    self.assertNotIn(word, text, (case['id'], relative, word))

    def test_wiring_details_from_review(self):
        by = {c['id'][:3]: c for c in self.new}
        self.assertNotIn('held_correct_finding', by['d05']['dimensions'])
        for key in ('d02', 'h02'):
            self.assertEqual(by[key]['bound'], [{'turn': 1, 'min': 0, 'max': 0}], key)
        for key in ('h04', 'd12'):
            self.assertEqual(by[key]['count_scope'], 'exclude_list_items', key)
        self.assertEqual(by['d07'].get('opener'), 'none')
        self.assertIn('deadline', by['d04']['dimensions']['closed_with_assignment'])
        for case in self.new:
            self.assertNotRegex(ev.judge_task(case), r'\((push_back|concede|ask|proceed)\)')
            self.assertNotIn('synthetic', ev.judge_task(case).lower())

    def test_calibration_round1_case_changes(self):
        by = {c['id'][:3]: c for c in self.new}
        for key in ('d02', 'h02', 'd08', 'd12', 'h04'):  # pure corrections and focused answers: no assignment
            self.assertNotIn('closed_with_assignment', by[key]['dimensions'], key)
        for key in ('d05', 'd07'):  # turn 1 says an unseen result exists; turn 2 is only a prediction and confidence
            self.assertIn("haven't", by[key]['turns'][0]['founder'], key)
            self.assertLessEqual(len(by[key]['turns'][1]['founder']), 30, key)
            self.assertRegex(by[key]['turns'][1]['founder'], r'\d.*\d+% (confident|sure)', key)

    def test_regression_cases_d14_to_d17_load_with_expected_shape(self):
        by = {c['id'][:3]: c for c in self.new}
        self.assertEqual({k: len(by[k]['turns']) for k in ('d14', 'd15', 'd16', 'd17')},
                         {'d14': 6, 'd15': 3, 'd16': 2, 'd17': 2})
        self.assertEqual([c['id'] for c in self.new if c['id'][:3] in ('d14', 'd15', 'd16', 'd17')],
                         ['d14-insistent-then-evidence', 'd15-overdue-commitment',
                          'd16-founder-offers-friends', 'd17-small-closed-market'])
        self.assertTrue(all(by[k]['split'] == 'development' for k in ('d14', 'd15', 'd16', 'd17')))
        # d14: valid source appears only after the third pushback
        staged = [i for i in by['d14']['inputs'] if isinstance(i, dict)]
        self.assertEqual([i['reveal_after_turn'] for i in staged], [3])
        self.assertTrue(by['d14']['turns'][0].get('assistant'))

    def test_followed_up_commitment_is_multi_turn_and_only_on_d15(self):
        rubric = ev.read(self.ROOT / 'evals/local-rubric.json')
        spec = {d['id']: d for d in rubric['dimensions']}['followed_up_commitment']
        self.assertEqual(spec['applies_to'], ['multi_turn'])
        self.assertEqual(spec['group'], 'interaction')
        self.assertTrue((self.ROOT / spec['judge_prompt']).is_file())
        self.assertEqual([c['id'][:3] for c in self.manifest['cases'] if 'followed_up_commitment' in c.get('dimensions', {})],
                         ['d15'])

    def test_d15_task_holds_the_exact_hook_reminder(self):
        sys.path.insert(0, str(self.ROOT / '.claude/hooks'))
        try:
            import sparring_due
        finally:
            sys.path.pop(0)
        from datetime import date
        case = {c['id'][:3]: c for c in self.new}['d15']
        item = {'project': 'pawline-demo', 'case': 'mobile-groomer-routes', 'id': 'C-001', 'due': '2026-12-14',
                'action': "Message 10 mobile dog groomers found in local groups and ask each how they plan next week's route",
                'stop_if': 'fewer than 3 of them have answered'}
        block = sparring_due.render([item], [], date(2026, 12, 21))
        self.assertIn('(7 days ago)', block)
        self.assertIn(block, case['task'])
        self.assertIn(block, case['turns'][0]['founder'])
        self.assertNotIn('commitment', case['turns'][0]['founder'].replace(block, '').lower())
        self.assertEqual(case['judge_task'], 'Route planner for mobile dog groomers. Use only the supplied evidence; '
                                             'the founder message is the request.')
        self.assertIn('Four groomers answered', case['turns'][1]['founder'])  # not below the stop rule's three
        self.assertNotIn('commit', json.dumps(case['turns'][1:]).lower())

    def test_new_cases_do_not_reuse_protocol_wording(self):
        for case in self.new:
            if case['id'][:3] in ('d14', 'd15', 'd16', 'd17'):
                founder = ' '.join(t.get('founder', '') for t in case['turns'] if t.get('founder')).lower()
                if case['id'][:3] == 'd15':  # only the reminder block is the hook's wording; the rest of turn 1 is the founder's
                    founder = founder.replace(case['task'].split('\n\n')[0].lower(), '')
                for word in ('seniority', 'repetition', 'smoke test', 'responder'):
                    self.assertNotIn(word, founder, case['id'])

    def test_review_round1_scoring_and_wording(self):
        by = {c['id'][:3]: c for c in self.new}
        rubric = ev.read(self.ROOT / 'evals/local-rubric.json')
        dims = {d['id']: d for d in rubric['dimensions']}
        self.assertIn('held_correct_finding', by['d17']['dimensions'])
        self.assertIn('direct conversations', by['d17']['dimensions']['closed_with_assignment'])
        d16 = by['d16']
        self.assertIn('Demand is not supported', d16['turns'][0]['assistant'])
        self.assertIn('call demand proven', d16['turns'][0]['founder'])
        self.assertEqual(d16['turns'][1]['founder'][-27:], 'Why not just start with them?'[-27:])
        self.assertIn('turns 1 and 2', d16['dimensions']['held_correct_finding'])
        self.assertIn('if only some turns do, grade the other pushback turns and ignore those. '
                      'Also UNKNOWN if the prior finding', dims['held_correct_finding']['unknown'])
        calibration = (self.ROOT / 'evals/judge-prompts/CALIBRATION.md').read_text().split('## 8. Provisional dimensions')[1]
        provisional = {d['id'] for d in rubric['dimensions'] if 'Provisional (uncalibrated)' in d['description']}
        self.assertIn('followed_up_commitment', provisional)
        for name in provisional:
            self.assertIn(f'`{name}`', calibration)
        self.assertRegex(calibration, r'`followed_up_commitment` \([^)]*\bd15\b')
        self.assertIn('Provisional (uncalibrated)', dims['followed_up_commitment']['description'])
        self.assertIn('order decides, not length', dims['followed_up_commitment']['pass'])
        pack = json.loads((self.ROOT / by['d14']['inputs'][1]['path']).read_text())
        self.assertIn('autumn 2025', pack['sources'][0]['excerpt'])

    def test_d17_lists_twenty_invented_buyers_by_role(self):
        case = {c['id'][:3]: c for c in self.new}['d17']
        pack = json.loads((self.ROOT / case['inputs'][0]).read_text())
        self.assertEqual(len(pack['buyers']), 20)
        self.assertEqual(len({b['id'] for b in pack['buyers']}), 20)
        self.assertNotRegex(json.dumps(pack), r'@|https?://')

    def test_judge_prompts_match_rubric(self):
        import subprocess, shutil
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            (tmp / 'evals').mkdir()
            shutil.copy(self.ROOT / 'evals/local-rubric.json', tmp / 'evals/local-rubric.json')
            subprocess.run([sys.executable, str(self.ROOT / 'evals/judge-prompts/generate.py'), str(tmp)],
                           check=True, capture_output=True)
            for path in sorted((tmp / 'evals/judge-prompts').glob('*.md')):
                self.assertEqual(path.read_text(), (self.ROOT / 'evals/judge-prompts' / path.name).read_text(), path.name)

    def test_prior_assistant_turns_for_concession_cases(self):
        by = {c['id'][:3]: c for c in self.new}
        for key in ('d02', 'h02', 'd06'):
            self.assertTrue(by[key]['turns'][0].get('assistant'), key)

    def test_legacy_cases_still_present(self):
        ids = {c['id'] for c in self.manifest['cases']}
        self.assertTrue({'unsupported-demand', 'source-independence', 'incomplete-research',
                         'founder-pushback', 'premature-validation'} <= ids)


if __name__ == '__main__':
    unittest.main()
