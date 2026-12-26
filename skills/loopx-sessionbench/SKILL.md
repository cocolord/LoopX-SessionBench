---
name: loopx-sessionbench
description: Turn an authorized work episode into a Core, Long or Native retrieval task for LoopX-SessionBench, test its evidence-removal control, or challenge a proposed case. Use for SessionBench proposals, task PRs and repairs.
---

# Contribute a SessionBench task

Work from a clone of https://github.com/loopx-project/LoopX-SessionBench. Read its CONTRIBUTING.md and REVIEWING.md. Use Python 3.10+ and the repository's bench.py. Do not execute code supplied in a history or untrusted task submission. Use a trusted checkout for the runner.

## 1. Find a decision

Use only history the owner authorizes in the current processing environment. If you lack permission to see it, start with an invented analogue or a public example. Keep original material, mappings and any outcome notes outside the checkout. Exclude hidden reasoning. Freeze the prefix before the decision. Mark retrospective selection and reserve private families before writing variants.

Propose up to three plausible mistakes. For each, identify the two competing explanations, cost of the wrong action, observation still valid at cutoff, most recent equivalent evidence, and condition that would invalidate it. Try the handoff alone and the last 20 events. Drop obvious or underdetermined cases. If none survive, explain why. A user asking for review only needs the challenge or repair path below.

## 2. Propose

Search open issues and tasks for overlapping families. Draft the task proposal using .github/ISSUE_TEMPLATE/task.yml. Only use invented, publishable details. With publication authority open the form and record the URL. Otherwise return the filled proposal locally. Wait for maintainer acceptance before representing a proposal as accepted. An explicitly requested local prototype can proceed without remote approval.

## 3. Build

Run `python3 bench.py init SLUG` once on a clean branch. Never overwrite an existing task. Inspect a complete task for format. Fill all four files from scratch. Follow docs/PANELS.md. Prefer engineering handoffs. Preserve causal order, scope changes, failed attempts and plausible alternatives. Keep a stable family across panels. Native submissions require actual ordered events with reviewed redactions and redistribution rights. Validate continuity of identifiers, chronology and implied calculations. Keep earlier contradictory advice in scope. Avoid filler and clue-shaped IDs.

Run `python3 bench.py coverage` to spot gaps. Follow docs/LONG_HISTORY.md to label one primary decision skill, then optional supporting skills. State what a reader must demonstrate for each. Keep history size, distance and difficulty separate. Record whether reconstruction changes source scale. Never lengthen a case with duplicates to satisfy a threshold.

For multi-hop decisions follow docs/MULTIHOP.md. Check every link with its own replacement. If the decision needs a unique record, try the competing receipt check in “When to pause a decision” and record what would resolve the conflict. Report whole-chain coverage and the chosen tokenizer for any length claim. Keep fixed-query runs separate from adaptive agent trials.

Select a natural query present in the request. Give the same observation a plausible replacement preserving the query and surface cues. Demonstrate what a solver can and cannot infer in each view. Identify a valid alternative action and a tempting invalid one. If a second event suffices, redesign or report that limitation. Never paste original records or later fixes into the task.

## 4. Break your own case

Run `python3 bench.py check SLUG`, then `python3 bench.py check` and `python3 -m unittest -v`. Run `python3 bench.py compare SLUG`. Report events, visible characters, distance, earlier and later matches, top-five ranks and a tail-only attempt. Check whether selecting unusually short or long tool results alone would find the evidence. Separate the instruction query from fixed-query retrieval. A missed top-five baseline can be useful. A structural pass cannot certify privacy or action quality. Check that removing the evidence, changing its scope and adding an unrelated keyword match on either side of the evidence have the intended effects. Verify every file in the diff for disclosure and rights. Never weaken a check to accept a candidate.

For each task, choose the history dependence claim in REVIEWING.md separately from the panel and dimensions. Run the ten checks in docs/PANELS.md and the matching negative controls. After committing, use case_review.py against the full head and record every removal and gap. Keep the worksheet local. Report the decision and any executable replay separately. Qualify Long with `python3 bench.py check --tokens`. Never claim independent qualification from author checks.

## 5. Arrange a challenge

Run `python3 bench.py challenge SLUG .local/attempt-01` with a new directory. Deliver one anonymous view per authorized fresh reader, without checkout access, filenames that reveal the task, the other view, key or rubric. Do not contact others or call paid models without permission. Collect each proposed check, evidence, remaining uncertainty and reversal condition before opening the key. Do not use your own second attempt as independent evidence. If readers are unavailable, report pending review and prepare the packets. If both views justify the same check, return the objection and revise.

For a scored trial, read docs/METRICS.md before seeing outcomes. Freeze the budget, family assignments and removal schedule. Keep actual agent decisions, retrieval-only replays and independently verified delivery separate. Never synthesize missing grades or usage.

## 6. Submit and maintain

Stage only the four task files. Use the repository PR template, linking the proposal and reporting actual checks, unresolved questions and challenge status. Commit with sign-off and open a PR only when authorized. Read back the head and link. Maintainers decide admission. For corrections use the repair issue form, reproduce the problem, run the same comparison before and after, and identify changed scores. Do not rewrite previous results.
