# Compare agent workflows

**中文**　固定查询衡量召回，受控查询比较有限预算下的决策，原生工具实验检验 Agent 自主完成工程任务的能力。每次改检索器先在开发集诊断，再冻结实现，最后用独立 Agent 在同一组工程题上和原生版本配对比较。保留无历史与自由读历史两个对照。

## Register the comparison before assigning agents

| Series | Entry point | Evidence access | Primary result |
|---|---|---|---|
| Fixed | `bench.py compare` | Same query for recency, literal, BM25, optional sess and Obelisk | Chain coverage at five, per panel |
| Controlled | `explore.py` | Agent chooses queries, five hits each, freeze number of rounds | [Paired decisions](METRICS.md) |
| State | `native.py TASK state` | Starting code only | Regression and priority choice |
| Free | `native.py TASK free` | Script the complete chronological file | Paired verified delivery |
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
