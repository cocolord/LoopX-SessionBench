# RFC · Build a tool another agent can use

English · [简体中文](AGENTIC_RETRIEVAL_RFC.zh-CN.md)

**Proposed, with an executable public pilot.** Extends [#87](https://github.com/loopx-project/LoopX-SessionBench/pull/87) using the [isolated solver](EXPERIMENTS.md) from [#82](https://github.com/loopx-project/LoopX-SessionBench/pull/82).

The operator fixes the outcome, resource limits, task families and independent verifier. Builders choose intermediate goals, counterexamples and how to iterate. Fresh solvers can start from code or tool help, search once, follow leads, batch queries in scripts or verify directly. Public tasks calibrate the harness. Confirmation needs independent families.

## Decision

An engineer investigating a rollback may discover the name of a failing scenario only after inspecting an earlier run. A second search can establish whether restoring the patch really fixed it. A ranking evaluated against a supplied phrase cannot tell us whether a new engineer can discover that path, act on it and finish the repair.

Give the builder [the product brief](../challenges/build-retriever/instruction.md). Fix a single development window, allow replaceable saves and one optional aggregate checkpoint. Checkpoint feedback is a cheap proxy. Freeze the last timely candidate from each attempt. Count missed deliveries, keep development cost and never substitute an earlier best version. Score the frozen products offline with fresh agents.

### Two acceptance trees

* **Builder-owned.** Decide what to measure locally, construct regressions and revise the working hypothesis. An author might track stale recommendations, time to find a reversal, or memory per indexed event. Keep local checks and notes with the work. No points for planning, tree size, tool calls or checkpoints. Only the executable crosses the boundary.
* **Operator-owned.** Freeze [the Goal specification](../acceptance.json) and panel before development. [The evaluator](../acceptance.py) checks the final digest, both histories against the executable source, the two expected actions, receipt coverage, observation time, repeated help probes and verifier consistency. Missing infrastructure receipts block scoring. Missing exports from a completed attempt score zero. Keep observed outcomes visible when the interface gate fails, but disqualify the tool from promotion.

The optional LoopX adapter invokes the existing TypeScript tree owner in memory. It never writes a Goal. A public run leaves independent confirmation unverified, so even perfect observations stay diagnostic. Without LoopX the report contains the bootstrap and observation documents only. The operator must audit isolation, model, budget, image pins, costs and task overlap separately.

### Product and agent boundary

The solver sees the checkout, handoff, permitted edits and access instructions. No reference query, answer key, sibling, artifact name, author session or verifier. It can use shell pipelines and batch calls. One solution can succeed with no search. The solver gets 40 shells within 600 seconds, at most 40 seconds and 16,000 returned characters per shell. Record calls into the product separately. Snapshot the export after each action. Only bytes observed within the window qualify.

The product receives only history and the arguments chosen by the solver, including help. A separate container shares the offline loopback interface and no files with the engineer. The service starts a fresh restricted Node process per call. This first edition permits arbitrary CLI design, with a 32 KiB response cap and no persistent index. Keep cold invocation overhead visible. A future persistent-index edition should meter preparation separately and discard state between views. Use trusted public exports and inspect modules before trials. This cooperative research harness does not qualify adversarial submissions.

## Run the public pilot

1. Run the [five builder configurations](BUILD_RETRIEVER.md#compare-loopx-builder-harnesses), then generate the [three paired exports](EXECUTION.md). Use the same six exports for all products. Review the run manifests and operator receipts. Do not show scores to any solver.
2. For each product, assign a fresh agent to each view in a preregistered randomized order. Put each private result in its own directory. The following runs one view, then scores all six after the others finish.

```bash
# Set exports, run, receipts and task to your private operator paths.
dest="$receipts/$(basename "$(dirname "$task")")/$(basename "$task")"
mkdir -p "$(dirname "$dest")"
python3 flash_solver.py "$task" candidate "$dest" --source "$run/final/submission.mjs"
# After all six independent trials
python3 acceptance.py "$exports" "$receipts" "$run" --loopx "$SESSIONBENCH_LOOPX"
```

The example uses a **paid** V4.1 Flash high agent with DEEPSEEK_API_KEY on the operator only. The provider receives the prompt and shell outputs. Use cleared public tasks only. To use a different agent, connect the [JSON-lines transport](EXPERIMENTS.md#operate-a-single-trial) with `native.py TASK candidate --source MODULE --receipt DEST/result`. Create DEST first. Keep stderr and receipts away from the agent. Record its actual usage independently. No model is needed to aggregate results.

### Outcomes and comparisons

* A view succeeds when regression and canary both pass. A family succeeds only if both views succeed independently. Primary score is the equal-weight mean across families. Also report strict pairs requiring the existing five reference IDs in both views. Correct IDs alone cannot establish understanding. Review alternative evidence before making a claim.
* Report development cost once and marginal solver cost per handoff, including failed attempts. Track elapsed time, cache hits, misses, output tokens, errors, returned bytes and observed use. Show matched wins, losses and ties over raw search. Report uncertainty over independent families. A single build does not establish a harness effect.
* Compare state alone, raw search, native sess and native Obelisk separately. Candidate-only measures the supplied interface. Augmented access measures voluntary adoption alongside raw search. Keep [feedback versus preplanned searches](METRICS.md#does-seeing-the-first-results-improve-the-next-search) separate. A multi-call trace alone cannot establish the causal benefit of adaptive search.
* The current pairs change the required CI choice while keeping the repair fixed. Extend to histories that change the implementation, missing-evidence checks and irrelevant changes. Split by source lineage. Hold back new families for confirmation and repeat with a second solver. Never promote these public families to a blind panel.
