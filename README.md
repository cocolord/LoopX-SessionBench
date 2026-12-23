# LoopX-SessionBench

**Can an agent use an earlier session to choose a better next action?**

[Propose a task](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=task.yml) · [Build with your agent](skills/loopx-sessionbench/SKILL.md) · [Review a task](REVIEWING.md) · [中文贡献指南](CONTRIBUTING.md#中文起步)

A harbour board is blank. A relay was down earlier. Should the next investigator inspect the network, the receiver or the display? The decisive observation is buried in a different session. Replace it with a plausible but uninformative record and ask whether the same action is still justified.

This GitHub repository is the source for tasks, submissions and reviews. Everything needed for the local checks is in the checkout. Use Python 3.10+ with the standard library. No dataset account, API key, LoopX installation or model calls are needed.

[What counts as success?](docs/METRICS.md) Score both sides of the decision under a fixed budget. Report evidence availability, correct use, harm and cost separately. The following quick start measures retrieval only.

## Try the pilot

```bash
git clone https://github.com/loopx-project/LoopX-SessionBench.git
cd LoopX-SessionBench
python3 bench.py check
python3 bench.py coverage
python3 bench.py compare
python3 -m unittest -v
```

| Task | Sessions | Events | Events after marked observation | Literal rank |
| --- | ---: | ---: | ---: | ---: |
| [Harbour reading](tasks/harbour-reading/) | 9 | 153 | 115 | 7 |
| [Gallery walk](tasks/gallery-walk/) | 9 | 153 | 107 | 8 |
| [Rink release](tasks/rink-release/) | 9 | 153 | 78 | 31 |
| [Canopy seams](tasks/canopy-seams/) | 8 | 121 | 57 | 5 |
| [Nursery trays](tasks/nursery-trays/) | 8 | 120 | 80 | 9 |

[Read the dimensions and baseline protocol](docs/LONG_HISTORY.md#compare-retrievers). Each task has a primary decision skill and may exercise others. Check evidence distance and test the recent tail separately. The comparison includes recency, literal search, BM25 and an optional Obelisk CLI run.

The literal baseline takes case-insensitive substring matches newest first. These synthetic development tasks include both top-five hits and misses. Keep them separate from blind evaluation. Rank measures retrieval only. Reader calibration and real task completion require separate evidence.

[Build a multi-hop task or compare LoopX and Obelisk with agent-chosen queries](docs/MULTIHOP.md).

## Contribute one decision

1. **Propose.** Search [open proposals](https://github.com/loopx-project/LoopX-SessionBench/issues?q=is%3Aissue+is%3Aopen+label%3A%22task+proposal%22) and submit a [task proposal](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=task.yml). A maintainer checks novelty and the need for history.
2. **Build.** Follow [the author guide](CONTRIBUTING.md). One directory contains the handoff, history, metadata and a separate judgment. Test both the real observation and its removal control.
3. **Review.** Run an [independent challenge](REVIEWING.md), then link the proposal from a pull request. You can also [report a shortcut](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=repair.yml) without authoring a task.

**中文**　从一次真实工作提炼出需要旧证据才能判断的决策。先提合成选题，再与 Agent 一起写题、跑基线、请独立读者挑战，最后提交 PR。真实轨迹与私有盲题保留在本机。

## Research and scope

[Case design](docs/METHODS.md) · [Long-history diagnostics](docs/LONG_HISTORY.md) · [Privacy and holdouts](docs/OPEN_EVALUATION.md) · [LoopX study protocol](https://github.com/loopx-project/loopx/blob/main/docs/architecture/rfcs/session-retrieval-benchmark-study-v0.md)

The proposal, implementation and review stages draw on [Terminal-Bench Science](https://github.com/harbor-framework/terminal-bench-science/blob/main/CONTRIBUTING.md). This project evaluates session retrieval with its own task format. The [LoopX](https://github.com/loopx-project/loopx) repository maintains Workbench provider checks. Record the exact Git commit, task families, access policy and budget with any result. [Apache-2.0](LICENSE).
