# RFC · Build a tool another agent can use

English · [简体中文](AGENTIC_RETRIEVAL_RFC.zh-CN.md)

**Proposed, with an executable public pilot.** Extends [#87](https://github.com/loopx-project/LoopX-SessionBench/pull/87) using the [isolated solver](EXPERIMENTS.md) from [#82](https://github.com/loopx-project/LoopX-SessionBench/pull/82).

The operator fixes the outcome, resource limits, task families and independent verifier. Builders choose intermediate goals, counterexamples and how to iterate. Fresh solvers can start from code or tool help, search once, follow leads, batch queries in scripts or verify directly. Public tasks calibrate the harness. Confirmation needs independent families.

## What should the next agent be able to do?

Build a tool that helps a fresh agent explore long engineering histories, understand what changed and why, and carry the work forward without repeating past mistakes.

For example, a handoff might say “retry the migration”. The last rollback may have been caused by an incompatibility that still affects one customer configuration. A useful tool lets the agent follow the rollback to the failing test, check what was fixed and decide whether to proceed, investigate further or stop.

The Acceptance Tree keeps this open-ended purpose in `objective` across evaluation settings. The current panel tests a narrower outcome. Even a perfect repair score cannot establish that the agent recognized an unsafe retry, knew when to ask for help or would succeed on a different project. Record such gaps and turn concrete failures into future cases. Freeze new criteria before the next comparison.

## Decision

An engineer investigating a rollback may discover the name of a failing scenario only after inspecting an earlier run. A second search can establish whether restoring the patch really fixed it. A ranking evaluated against a supplied phrase cannot tell us whether a new engineer can discover that path, act on it and finish the repair.

Give the builder [the product brief](../challenges/build-retriever/instruction.md). Fix a single development window, allow replaceable saves and one optional aggregate checkpoint. Checkpoint feedback is a cheap proxy. Freeze the last timely candidate from each attempt. Count missed deliveries, keep development cost and never substitute an earlier best version. Score the frozen products offline with fresh agents.

### Who defines acceptance?

* **Builder-owned.** Decide what to measure locally, construct regressions and revise the working hypothesis. An author might track stale recommendations, time to find a reversal, or memory per indexed event. Keep local checks and notes with the work. No points for planning, tree size, tool calls or checkpoints. Only the executable crosses the boundary.
* **Operator-owned.** Freeze [the Goal specification](../acceptance.json) and panel before development. [The evaluator](../acceptance.py) checks the final digest, both histories against the executable source, the two expected actions, receipt coverage, observation time, repeated help probes and verifier consistency. Missing infrastructure receipts block scoring. Missing exports from a completed attempt score zero. Keep observed outcomes visible when the interface gate fails, but disqualify the tool from promotion.

The optional LoopX adapter invokes the existing TypeScript tree owner in memory. It never writes a Goal. A public run leaves independent confirmation unverified, so even perfect observations stay diagnostic. Without LoopX the report contains the bootstrap and observation documents only. The operator must audit isolation, model, budget, image pins, costs and task overlap separately.

### Two independent layers and one objective

Use the same frozen product, model, effort and histories. Start a fresh conversation and container for every view in each layer. Never transfer citations, decisions, code, scores or memory between solvers. Match the two views of each family within a preassigned round.

| Level | Primary measure | Denominator | Diagnostics |
| --- | --- | --- | --- |
| L1 retrieval quality | `evidence_complete` finds all five reference events | views × rounds | mean evidence recall, time, tool use, cost |
| L2 downstream utility | `paired_success` passes regression and picks the right CI action on both views | families × rounds | strict pairs with correct citations on both sides, time, cost |

**This edition uses L2 `paired_success` as its primary measure.** Under matched budgets, how often do both versions ship successfully? Weight each preassigned family and round equally. Report L1 separately to investigate evidence discovery and use. L2 alone cannot establish the tool's contribution.

**Joint success is diagnostic only.** For `joint_success`, require complete L1 evidence on both views and a passing L2 pair in the same family and round. If only retrieval succeeds in round one and only delivery in round two, both layers score 50% and overlap is zero. Swapping the two L1 outcomes raises overlap to 50% without changing any repair. The primary stays at 50% in both cases. Never pool best attempts across rounds.

Freeze families, model, budgets, repeats and tariffs in advance. Report paired L2 differences against no history and free search and the gap to an evidence-supplied oracle. Match by family and round. Mark absent comparisons unavailable. Break out build, retrieval and downstream costs. See the [quality plan](QUALITY_PLAN.md).

L1 hides the checkout, engineering submit helper and raw history. The agent starts with the handoff and `recall --help`, with 20 shells in 300 seconds for adaptive queries and scripts. Write a JSON array of up to five unique positive integer sequence numbers to `/out/submission.json`. The last timely array wins, in any order. Missing, malformed and oversized lists score zero. Recall is reference hits divided by five. Keep fixed-query Top-5 as a separate development diagnostic. L1 still depends on the tool user. Event numbers may survive a change in content across views. Inspect L2 decisions to assess understanding of the change.

[Matched L2 studies](EXPERIMENTS.md#match-l2-controls) freeze each build separately and align families, histories, rounds and solver budgets. Compare against no history, free search, five supplied events, paginated BM25, native sess and Obelisk. Report candidate minus control, wins, ties, losses, costs including failures and sensitivity to dropping one source group at a time. Omit the range for a single group. Never retrofit old receipts.

### Submission after the shell limit

Under `final-only-v2`, every arm gets one data-only reply when the last shell returns with time remaining. On `final_only`, L1 can reply with an array of event numbers. L2 can only supply an object with `target` and `evidence`. The operator freezes permitted files before requesting that decision. No further search, scripts or code changes are possible. Charge the last model request inside the original deadline. A JSON `null`, EOF or late answer keeps the previous timely export. A timely invalid replacement scores zero.

The scorer treats unversioned receipts as `shell-v1` and rejects mixed protocols. Inspect per-layer `outcomes` to distinguish missing submissions, timeouts without submission, invalid exports, incomplete evidence, failed repairs and incorrect actions. A later timeout leaves an on-time export eligible. Missing infrastructure receipts block scoring. Replaying old misses cannot establish how many the new protocol recovers. Compare protocols only in new paired trials.

### Product and agent boundary

The L2 solver sees the checkout, handoff, permitted edits and access instructions. No reference query, answer key, sibling, artifact name, author session or verifier. It can use shell pipelines and batch calls. One solution can succeed with no search. The solver gets 40 shells within 600 seconds, at most 40 seconds and 16,000 returned characters per shell. Record calls into the product separately. Snapshot the export after each action. Only bytes observed within the window qualify.

In the default stateless track the product receives only history and the arguments chosen by the solver, including help. A separate container shares the offline loopback interface and no files with the engineer. The service starts a fresh restricted Node process per call. Design the CLI freely within the 32 KiB response cap. The [matched L2 protocol](EXPERIMENTS.md#choose-the-product-before-the-run) also supports an opt-in index for one view. Rebuild the JSON index on each view with a five-second deadline and an 8 MiB cap. Charge actual build time inside setup, then add solver time. Report raw-history augmentation separately as exploratory. Keep two-layer scoring on the default product and avoid pooling tracks. Use trusted public exports and inspect modules before trials. This cooperative research harness does not qualify adversarial submissions.

## Run the public pilot

For new experiments, [freeze both layers together](EXPERIMENTS.md#share-one-delivery-trial-across-both-layers).
The study checks each receipt against its scheduled round and reuses the
candidate repair for comparisons. Swapping one view across rounds can
change paired success even when the number of passing repairs stays fixed.

The smaller standalone example below uses directory order. Its
`receipt_study` is null when all rows lack assignment labels. If labels are
present, every row must carry the same lowercase SHA-256 study digest and
an integer `round` matching its directory. Consistent labels alone cannot
verify a frozen plan. Changing labels or verifier timings on a copied
attempt cannot make it count twice.

Use a dedicated receipt root. Both two-layer readers reject `result`,
`attempt` and `usage` files outside the scheduled trial directories.
If a run stops, preserve its directory and account for the interruption
before scheduling a retry. The reader cannot detect work moved outside
the root or verify the provider bill.

1. Run the [five builder configurations](BUILD_RETRIEVER.md#compare-loopx-builder-harnesses), then generate the [three paired exports](EXECUTION.md). Use the same six exports for all products. Review the run manifests and operator receipts. Do not show scores to any solver.
2. Freeze rounds, model, budget and scheduling before trials. For one tool, this example launches **36 paid solver trials** over three rounds. Each trial can make multiple model requests. Set `exports`, `run` and a new private `receipts` directory. For multiple tools, randomize the schedule in advance and keep separate receipt roots.

```bash
set -eu
for round in 1 2 3; do
  for brief in "$exports"/*/*/instruction.md; do
    task=$(dirname "$brief")
    view="$(basename "$(dirname "$task")")/$(basename "$task")"
    python3 flash_solver.py "$task" evidence "$receipts/$round/L1/$view" --source "$run/final/submission.mjs"
    python3 flash_solver.py "$task" candidate "$receipts/$round/L2/$view" --source "$run/final/submission.mjs"
  done
done
python3 acceptance.py "$exports" "$receipts" "$run" --repeats 3
```

Only the operator holds DEEPSEEK_API_KEY. V4.1 Flash high receives the prompt and shell outputs. Use cleared public tasks only. Other models can use the [JSON-lines protocol](EXPERIMENTS.md#operate-a-single-trial) with `evidence` and `candidate`. Record actual `model` and `effort` in the operator receipt. Scoring needs no model. Missing receipts, exact replay and solver mismatches block scoring.

Optionally append `--rates MISS HIT OUTPUT` for per-layer estimates in one currency per million uncached input, cache-hit and output tokens. Account for changing tariffs separately per request. Add `--loopx "$SESSIONBENCH_LOOPX"` for in-memory evaluation with a [composition-aware checkout](https://github.com/loopx-project/loopx/pull/12303). The joint diagnostic uses `external`. SessionBench verifies matched pairs. LoopX aligns child readings with the candidate and enforces gates. Omitting `--repeats` retains the old single-round L2 directory layout and produces no joint score.

### Outcomes and comparisons

* A view succeeds when regression and canary both pass. A family succeeds only if both views succeed independently. The L2 score is the equal-weight mean across families. Also report strict pairs requiring the existing five reference IDs in both views. Correct IDs alone cannot establish understanding. Review alternative evidence before making a claim.
* Report development cost once and marginal solver cost per handoff, including failed attempts. Track elapsed time, cache hits, misses, output tokens, errors, returned bytes and observed use. Show matched wins, losses and ties over raw search. Report uncertainty over independent families. A single build does not establish a harness effect.
* Compare state alone, raw search, native sess and native Obelisk separately. Candidate-only measures the supplied interface. Augmented access measures voluntary adoption alongside raw search. Keep [feedback versus preplanned searches](METRICS.md#does-seeing-the-first-results-improve-the-next-search) separate. A multi-call trace alone cannot establish the causal benefit of adaptive search.
* In all three [public repair pairs](EXECUTION.md), one historical observation changes both the required behavior and the priority CI check. The starting code and probes stay the same. The added release requirements are synthetic. To test the distinction, keep the correct CI choice and submit the sibling repair. The behavior check must fail. Regenerate both exports and keep earlier fixed-repair results separate. Future controls should remove decisive evidence or change an irrelevant detail. Split by source lineage. Hold back new families for confirmation and repeat with a second solver. Never promote these public families to a blind panel.
