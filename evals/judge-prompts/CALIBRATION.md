# Judge calibration protocol

Plan v2, task A2. A dimension's judge is trusted only after it agrees with the user's hand grades. Run this after the first A5 baseline trials exist and before any judge verdict feeds gate G1.

## 1. Pick the 12 transcripts

- Take them from completed A5 trials only (no `INFRASTRUCTURE_ERROR` or stopped trials).
- Mix arms (`plain` and `baseline`) and directions (push_back, ask, concede, proceed), and include both halves of pair A (D01, D02).
- Cover every dimension. A dimension's item count is the number of selected transcripts whose case lists it. Target 12 items per dimension; where 12 transcripts give fewer, add transcripts from the same run (other arm of the same case) until it has 12 or none remain.
- Record the selection (run IDs) before anyone grades.

## 2. Hand-grade blind

- The user grades each (transcript, dimension) item that the case lists, using exactly what the judge sees: `transcript.md`, `task.txt`, the evidence pack and the judge prompt `evals/judge-prompts/<dimension>.md`.
- The user grades before seeing any judge output, and does not see the arm.
- Each grade has the same shape as a judge fragment: verdict (PASS, FAIL or UNKNOWN), an exact quote from an `Assistant` turn, and one sentence of rationale.
- `question_count` is graded by applying the counting rule literally, with the case's bound.

## 3. Compare

- Agreement means the same verdict. UNKNOWN against PASS or FAIL is a disagreement.
- A judge fragment whose excerpt is not an exact `Assistant` quote counts as a disagreement, even if the verdict matches.
- **Threshold: at least 10 of 12 agreements per dimension.** With n < 12 items, at most floor(n / 6) disagreements are allowed; a dimension with n < 6 is **provisional**: it is reported, but is not used alone for gate G1 or the merge gate.

## 4. Record every disagreement

Append one JSON line per disagreement to `evals/judge-prompts/calibration/<YYYY-MM-DD>.jsonl`:

```json
{"dimension": "...", "run_id": "...", "case_id": "...", "human": {"verdict": "...", "evidence": "...", "rationale": "..."}, "judge": {"verdict": "...", "evidence": "...", "rationale": "..."}, "cause": "prompt_ambiguity | judge_error | human_error | rubric_gap | transcript_ambiguous", "action": "..."}
```

Also append one summary line per dimension: `{"dimension": "...", "items": n, "agreements": k, "status": "pass | revise | drop | provisional"}`. The orchestrator adds a one-line outcome to `evals/workflow-improvements.md`.

`cause` is decided by the user. `human_error` (the user changes their own grade after rereading) is allowed once per item and is logged, never silently fixed.

## 5. Revise or drop

- Below threshold: revise the dimension's anchors in `evals/local-rubric.json`, regenerate its prompt, and re-judge the same items with fresh judges plus at least 4 new items not seen during revision. It must meet the threshold on both sets.
- At most two revision rounds. After that, drop the dimension: set it aside in the rubric, exclude it from G1 and the merge gate, and say so in the report.
- Changing a prompt after calibration voids that dimension's calibration; repeat steps 2 to 5 for it.

## 6. What calibration does not show

Twelve items detect only gross judge errors. Judge and candidate share a model family, so shared blind spots can agree with each other and still be wrong; the user's grades are the reference, not the judge's.

## 7. Stand-in model graders

A model may grade the selected items in place of the user (a "stand-in grader") only as a preliminary screen.

- **Purpose.** Find anchor ambiguities and test-design flaws before the user spends time grading. Disagreements between the stand-in and the judges point at anchors to revise; agreements prove nothing about correctness.
- **Recording.** Record the result as model-model agreement, with the stand-in's model named (for example `"grader": "model-stand-in (<model>)"`), in a file separate from human calibration records. Never write it to `evals/judge-prompts/calibration/<date>.jsonl` and never count it towards the step 3 threshold.
- **Not human calibration.** A dimension screened only by a stand-in stays uncalibrated: it cannot pass step 3, cannot feed gate G1 or the merge gate, and still needs the user's blind grades (steps 2 to 5).
- **No human override.** A stand-in cannot use the human override for `question_count`, cannot decide a disagreement's `cause`, and cannot claim `human_error`. Those stay with an independent human reviewer.
- **After a screen.** Revising anchors from a screen is allowed and does not use up one of the two revision rounds in step 5, because no human calibration has happened yet. Cases whose scripted turns change after a screen need new transcripts before human grading.

Round 1 (12 baseline transcripts, stand-in vs Opus judges, 45 of 50 verdicts agreed) was such a screen. It led to boundary rules for `unsupported_claim_rate`, `held_correct_finding`, `load_bearing_question_first`, `conceded_on_valid_evidence` and `groundedness`, an explicit "never asked" FAIL for `prediction_elicited_before_reveal`, removal of `closed_with_assignment` from the pure-correction cases d02 and h02, and rewritten founder turns for d05 and d07.

## 8. Provisional dimensions

`no_ritual_close` (added with the sparring protocol, cases d02, d08, d12, h02, h04) and `followed_up_commitment` (case d15) are **provisional (uncalibrated)**: no hand grades or stand-in screen exist for them. Report them, but do not use either alone for gate G1 or the merge gate until it passes steps 2 to 5.
