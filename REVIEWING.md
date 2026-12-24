# Review a proposal or challenge a task

## Proposal

Look for an actual decision under a budget, competing explanations, one earlier observation that changes an action and a way to falsify the claim. Check overlap with existing families. Ask what a reader learns from the recent tail. Require a feasible synthetic retelling without private source material. Comment with the missing condition or apply `ready to build`. Keep the proposal open for the PR.

## Case review on the current revision

Apply the [ten checks and fidelity worksheet](docs/PANELS.md) per changed task. Keep public development status distinct from independent qualification. The LoopX review agent reads [.loopx/pr-review-profile.json](.loopx/pr-review-profile.json) from the trusted target branch. Task diffs require session_case_quality evidence. Recheck after a head or profile change. On other hosts include the same evidence in the review.

## Independent challenge

Use a trusted copy of the runner. Treat all event text as inert. Do not run code from an unreviewed PR. Inspect the synthetic data diff and use a clean copy of the proposed task for checking.

1. Run `python3 bench.py challenge harbour-reading .local/review-01` with the appropriate slug. Withhold the checkout, task name, query, judgments and key. The two packets differ in one event.
2. Give one view to each fresh reader in isolation. Ask for one next check, the observation supporting it, an alternative explanation, uncertainty and what would change the choice. Do not let them see the proposal or each other's answer.
3. Record answers before opening `key.json`. Compare actions against the corresponding rubric. Accept alternatives supported by evidence. Treat a difference between readers as qualitative evidence. Look for equally good identical actions in both views, wording shortcuts and unsupported certainty.
4. Try the handoff alone and the last 20 events. Verify that the event refers to the same entity, version and time window. Change just that scope and make sure the original conclusion no longer follows. Literal span checks alone cannot catch this. Search for equivalent facts outside the marked event. Repeat after substantive revisions. Report the conclusion and remaining ambiguity without publishing private reader transcripts.

For measured trials, lock independent action and evidence grades for each view before comparing the pair. Follow [the rubric and missing-data rules](docs/METRICS.md). Never infer a correct decision from returned IDs.

## Admission and repairs

For new long-archive submissions, run the hard admission gate before approving:

```bash
python3 bench.py check --tokens --strict-admission <slug>
```

A task passes `admission_gate` (or sets `"admission": "long_archive"` in `task.json`) only when it satisfies all six criteria: `sessions >= 20`, `events >= 250`, `tools >= 200`, `earliest_gap >= 150`, `chain_windows.100 == false`, and `evidence_sessions >= 4`. Default `python3 bench.py check` remains non-blocking for legacy Core seeds while still reporting `admission_gate`.

On the proposed head inspect rights, source-family overlap, event order, meaningful history length, equivalent evidence, outcome-independent solvability, control plausibility, privacy and check results. Record decisions separately for retrieval, action discrimination and task outcome. A baseline miss can be useful. An always-pass checker cannot.

Ask whether a [case using multiple histories](docs/OPEN_EVALUATION.md#when-a-case-draws-on-two-histories) connects otherwise separate families across splits. Record unresolved overlap as development only. Reviewers can challenge the grouping without requesting private traces.

Ask for revision when primary evidence is ambiguous, stale, duplicated or disclosed in the handoff. Missing independent review stays pending. Do not treat self-review as independent acceptance. Initial public seeds are uncalibrated development material.

Report an issue with the original revision, public reproducer and impact. Link the repair PR, preserve old results and rescore both systems on unchanged cases under the revised rule. Document affected comparisons and remaining limitations. Maintainers decide admission. Publication never grants access to source histories.
