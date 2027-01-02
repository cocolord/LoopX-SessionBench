# LoopX-SessionBench

**Can an agent use an earlier session to choose a better next action?**

**[Replay your first handoff · 从一道发布题开始](docs/FIRST_HANDOFF.md)**

The Mac signing worker reconnects. Should you check an old receipt or
send the job again? Change one earlier agreement and the right action
reverses. Run both histories locally and inspect what reached the queue.

同一条待办，为什么照做一次能交付，另一次却耽误发布？用 Python 和 SQLite
回放两种历史，试着骗过裁判。可以先[报一个反例](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=repair.yml)，也可以和 Agent 一起出题。

[Share an idea · 三问选题](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=idea.yml) · [Propose a task](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=task.yml) · [Build with your agent](skills/loopx-sessionbench/SKILL.md) · [Review a task](REVIEWING.md) · [中文贡献指南](CONTRIBUTING.md#中文起步)

The [public development snapshot](https://github.com/loopx-project/LoopX-SessionBench/tree/b4bb29202109dbb275e7bb9560fbe549cd37cc61/tasks)
has 29 tasks across 25 labeled families (14 Core, 8 Long, 7 Native).
Keep published cases and their variants out of blind evaluation.

[Reproduce the six-task reading experiment · 复跑六题检索实验](docs/READING_WINDOWS.md)

## Try the pilot

```bash
git clone https://github.com/loopx-project/LoopX-SessionBench.git
cd LoopX-SessionBench
python3 bench.py check
python3 bench.py coverage
python3 bench.py compare
python3 -m unittest -v
```

Five examples from the public catalog

| Task | Sessions | Events | Events after last required event | Anchor rank (literal) |
| --- | ---: | ---: | ---: | ---: |
| [Harbour reading](tasks/harbour-reading/) | 9 | 153 | 74 | 7 |
| [Gallery walk](tasks/gallery-walk/) | 9 | 153 | 65 | 8 |
| [Rink release](tasks/rink-release/) | 9 | 153 | 78 | 31 |
| [Canopy seams](tasks/canopy-seams/) | 8 | 121 | 57 | 5 |
| [Nursery trays](tasks/nursery-trays/) | 8 | 120 | 80 | 9 |

A release is already serving traffic. The reviewer asks for changes. Should you roll back, patch the standby build or spend the last review slot on it? [Check which tag was reviewed](tasks/rink-release/instruction.md), then see whether changing that receipt changes the decision.

[Read the dimensions and baseline protocol](docs/LONG_HISTORY.md#compare-retrievers). Each task has a primary decision skill and may exercise others. Check evidence distance and test the recent tail separately. The comparison includes recency, literal search, BM25 and an optional Obelisk CLI run.

The literal baseline takes case-insensitive substring matches newest first. The anchor is the observation used for the first replacement. Its rank says nothing about whether the other links were found. Run `python3 bench.py check` for the number of required events in each task and `python3 bench.py compare` for complete-chain retrieval. These synthetic development tasks include both top-five hits and misses. Keep them separate from blind evaluation. Rank measures retrieval only. Reader calibration and real task completion require separate evidence.

[Build a multi-hop task or compare LoopX and Obelisk with agent-chosen queries](docs/MULTIHOP.md).

## Contribute one decision

1. **Propose.** Search [open proposals](https://github.com/loopx-project/LoopX-SessionBench/issues?q=is%3Aissue+is%3Aopen+label%3A%22task+proposal%22) and submit a [task proposal](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=task.yml). A maintainer checks novelty and the need for history.
2. **Build.** Follow [the author guide](CONTRIBUTING.md). One directory contains the handoff, history, metadata and a separate judgment. Test both the real observation and its removal control.
3. **Review.** Run an [independent challenge](REVIEWING.md), then link the proposal from a pull request. You can also [report a shortcut](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=repair.yml) without authoring a task.

**中文**　从一次真实工作提炼出需要旧证据才能判断的决策。先提合成选题，再与 Agent 一起写题、跑基线、请独立读者挑战，最后提交 PR。未脱敏的原件与私有盲题留在本机。

## More experiments · 继续实验

[Run the executable Native pilot](docs/EXECUTION.md) to repair a pinned LoopX checkout and choose a CI regression from history. Three pairs include isolated verification and a code-only control.

[Create or revise an Acceptance Tree · 创建与修订验收树](challenges/acceptance-tree/README.md) for a repaired handoff and a two-route migration. [Audit two green checks · 核对两份通过记录](challenges/acceptance-tree/README.md#two-green-checks) and rerun only the missing work.

[Finish a warehouse shift · 同轮交接与补测](challenges/shift-export/README.md) with two green receipts, a fallible suggestion and a live SQLite export.

[Take over a release queue · 同轮接手发布队列](challenges/signing-handoff/README.md) using the existing Long archive. Resolve a missing record and commit the remaining operation.

[Reserve before the final sweep · 先预约，再决定是否发出](challenges/release-handoff/README.md) on the Long export incident. Commit the first choice before seeing the remaining tests.

[Keep valid work and finish the rest · 同轮保留与补做](challenges/continuity/README.md) across two Long archives and a two-entry policy migration.

[Compare agent workflows](docs/EXPERIMENTS.md) across code-only, free history, native LoopX sess and native Obelisk. Keep fixed-query and controlled search scores separate.

[Research proposals · 研究提案](docs/rfcs/README.md) cover changes to shared evaluation rules. [同一决策，三种测量](docs/rfcs/one-decision-three-measurements.zh-CN.md) explains how to trace a decision from evidence to verified delivery.

## Research and scope

[Core, Long and Native](docs/PANELS.md) cover compact decisions, distant evidence and cleared real workflows. Pick an engineering handoff, preserve the competing explanations and run the ten checks. 同一个真实决策可以贡献精炼题、长程重建题和经授权脱敏的原生题。按层报告，按来源去重。

This GitHub repository is the source for tasks, submissions and reviews. Standard offline checks use Python 3.10+ with the standard library. Long qualification also needs [token measurement](docs/PANELS.md#run-and-challenge). No dataset account, API key, LoopX installation or model calls are needed.

[What counts as success?](docs/METRICS.md) Score both sides of the decision under a fixed budget. Report evidence availability, correct use, harm and cost separately.

[Build a session retriever](docs/BUILD_RETRIEVER.md) is a multi-stage engineering challenge. One agent builds a scriptable CLI. Separate agents recover evidence (L1) and repair unfamiliar code (L2). Score [verified L2 pairs under matched budgets](docs/AGENTIC_RETRIEVAL_RFC.md). Report L1 evidence recovery separately and use joint success only to diagnose overlap. Top-five retrieval is a development check. [中文 RFC](docs/AGENTIC_RETRIEVAL_RFC.zh-CN.md) Choose fixed phases or let the agent decide when to request feedback under [one time budget](docs/BUILD_RETRIEVER.md#autonomous). [Compare plain Codex, LoopX Turn and heartbeat](docs/BUILD_RETRIEVER.md#compare-loopx-builder-harnesses).

[Case design](docs/METHODS.md) · [Long-history diagnostics](docs/LONG_HISTORY.md) · [Canonical trajectory contract](docs/TRAJECTORY_CONTRACT.md) · [Privacy and holdouts](docs/OPEN_EVALUATION.md) · [LoopX study protocol](https://github.com/loopx-project/loopx/blob/main/docs/architecture/rfcs/session-retrieval-benchmark-study-v0.md)

The proposal, implementation and review stages draw on [Terminal-Bench Science](https://github.com/harbor-framework/terminal-bench-science/blob/main/CONTRIBUTING.md). This project evaluates session retrieval with its own task format. The [LoopX](https://github.com/loopx-project/loopx) repository maintains Workbench provider checks. Record the exact Git commit, task families, access policy and budget with any result. [Apache-2.0](LICENSE).
