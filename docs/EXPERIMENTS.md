# Compare agent workflows

**中文**　固定查询衡量召回，受控查询比较有限预算下的决策，原生工具实验检验 Agent 自主完成工程任务的能力。每次改检索器先在开发集诊断，再冻结实现，最后用独立 Agent 在同一组工程题上和原生版本配对比较。保留无历史与自由读历史两个对照。

## Register the comparison before assigning agents

| Series | Entry point | Evidence access | Primary result |
|---|---|---|---|
| Fixed | `bench.py compare` | Same query for recency, literal, BM25, optional sess and Obelisk | Chain coverage at five, per panel |
| Controlled | `explore.py` | Agent chooses queries, five hits each, freeze number of rounds | [Paired decisions](METRICS.md) |
| State | `native.py TASK state` | Starting code only | Regression and priority choice |
| Free | `native.py TASK free` | Script the complete chronological file | Paired verified delivery |
| Evidence supplied | `native.py TASK oracle` | Five reference events in chronological order, without the CI target or patch | Paired verified delivery |
| Agent BM25 | `native.py TASK bm25` | Adaptive queries through `recall`, with pagination and event slices | Paired verified delivery |
| Native sess | `native.py TASK sess --source LOOPX` | Workbench retrieval API via local sess command | Paired verified delivery |
| Native Obelisk | `native.py TASK obelisk --source PACKAGE` | Installed CLI including JS queries | Paired verified delivery |
| Product | `native.py TASK candidate --source MODULE` | Only the submitted recall CLI | [Paired delivery and evidence](AGENTIC_RETRIEVAL_RFC.md) |
| Augmented | `native.py TASK augmented --source MODULE` | Same CLI plus raw history | Adoption and gain over free search |

Keep a private run sheet with one preassigned row per family, view, arm and repetition. Freeze source and dependency revisions, image, instructions, model, effort, budgets and randomization seed. Group shared origins per [open evaluation](OPEN_EVALUATION.md). Never pool different series. Keep development families separate from fresh confirmation families. Use another arm for combined raw and native access. Count build time separately.

## Operate a single trial

Generate the [offline Docker tasks](EXECUTION.md) first. Use trusted local exports, Docker images and pinned dependencies only. Use Python 3.11+, a clean LoopX checkout with Node 24 compatible daemon sources, and the installed package directory for Obelisk CLI 0.5.0. No agent needs host access.

```bash
npm install --prefix .local/tools --ignore-scripts @obelisk-apps/cli@0.5.0
export SESSIONBENCH_LOOPX=../loopx-source
export SESSIONBENCH_OBELISK_PACKAGE=.local/tools/node_modules/@obelisk-apps/cli
export SESSIONBENCH_NATIVE_TASK=$(find .local/exec-01/adoption-canary -mindepth 1 -maxdepth 1 -type d | head -1)
python3 -m unittest -v test_native
python3 native.py "$SESSIONBENCH_NATIVE_TASK" sess --source "$SESSIONBENCH_LOOPX"
```

The operator connects a fresh agent to stdin/stdout only. Give it the first JSON packet and send one JSON string per line, for example `"pwd"`. Each reply carries stdout and stderr combined, exit code and truncation. End input after the agent runs the export helper. Read the score privately on stderr. Keep the controller, Docker socket, task directory, judge and other agents outside the solver. Enforce the agent deadline externally including idle time. An infrastructure error requires investigation. An invalid or missing submission earns zero.

If the final shell reply contains `final_only`, send one JSON value on its own line within the original deadline. For evidence use an array such as `[2,7,11,15,24]`. For engineering use a gate such as `{"target":"suite","evidence":[2,7,11,15,24]}` against the frozen edits. Send `null` or EOF to keep the latest export. This reply never executes as a script. Report the protocol with costs and scores. Do not pool old `shell-v1` and new `final-only-v2` receipts.

The runner prepares one index before the brief, masks the history for all arms except free, then removes temporary source records. Generated IDs preserve event order for citations. In sess, e23 means event 23. Obelisk uses a UUID lookup. The operator must audit scripts for direct index reads, provider edits and grading interference. These are cooperative experiments, unsuitable for hostile submissions. Use cleared data only.

Each engineering arm gets 600 seconds and 40 terminal calls. The evidence arm gets 300 seconds and 20 calls. Both allow 40 seconds and 16,000 returned characters per call. A script can make many native requests. Keep provider limits and redactions. Record terminal calls separately from provider operations. The fixture projects text as user turns, so language, search and access patterns can transfer but real host tool metadata and live sync timing are missing.

Report code regression, priority choice, both together, and both plus exact evidence. Compare state with other arms on the first three. Count a family only when both views succeed. Include failed runs in total cost per success. Record cached and uncached input, output, model time, grading time and any unavailable costs. Report public results as development diagnostics.

## Match L2 controls

Before the first trial, create a private JSON object mapping **every** family
to an opaque connected-source ID. Group related decisions as described in
[open evaluation](OPEN_EVALUATION.md). When uncertain, group conservatively.
Do not count repeated solver calls as independent builds. Use a fresh study
directory per frozen build. Use the same predeclared solver configuration,
counterbalance order and retain the run sheet with the operator.

The following setup and report commands are offline. Set `exports` to the
trusted Docker exports, `run` to the sealed builder directory, `study` to a
new private path and `groups` to the JSON file. Optionally add `--rates MISS
HIT OUTPUT` in one currency per million tokens at freeze time.

```bash
python3 paired.py "$study" --freeze "$groups" --exports "$exports" --run "$run" \
  --rounds 3 --sess "$SESSIONBENCH_LOOPX" --obelisk "$SESSIONBENCH_OBELISK_PACKAGE"
python3 paired.py "$study"
```

**A live solver trial is paid.** Each round has two views per family for
each of `state free oracle bm25 sess obelisk candidate`. Three rounds on the
current pilot require 126 independent handoffs. Run the following once per
assigned tuple, with `view` equal to the relative `family/view` directory.
The operator keeps all paths, costs and reference keys outside the solver.

```bash
source_args=()
case "$arm" in
  candidate) source_args=(--source "$run/final/submission.mjs") ;;
  sess) source_args=(--source "$SESSIONBENCH_LOOPX") ;;
  obelisk) source_args=(--source "$SESSIONBENCH_OBELISK_PACKAGE") ;;
esac
python3 flash_solver.py "$exports/$view" "$arm" "$study/$arm/$round/$view" \
  --study "$study" --round "$round" "${source_args[@]}"
```

Use `python3 paired.py "$study"` again on the frozen checkout. Keep the
original study file immutable. The digest binds the runtime, task files,
providers, lineages and rates to the trial. Independently check image pins,
access isolation, provenance, ordering and provider identity. A digest
cannot certify the behavior of an operator or a remote model alias.

- Each family and round counts once. Both views must pass regression and
  choose the right CI action. A completed failed attempt counts against
  the arm. Missing receipts make that arm's score and contrasts unavailable.
  Observed tokens, solver seconds and estimated solver costs include failures.
  Account separately for builds, setup, grading and any unmetered usage.
- `candidate_minus_control` reports candidate pass rate minus each control
  rate. A negative oracle contrast means supplying evidence helped. Oracle
  is a diagnostic intervention. It offers no guarantee of success.
- Inspect wins, ties, losses and per-lineage effects. The leave-one-lineage-out
  range drops all rounds and families in one connected group together.
  This measures sensitivity, without claiming a confidence interval. It is
  unavailable for a single lineage. Public results remain calibration only.
- BM25 uses the same scoring rule as fixed queries. The agent may query
  repeatedly, page beyond five results and request slices, for example
  `recall rollback --offset 5 --limit 8 --start 0 --chars 300`.
