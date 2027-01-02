# Where should the next read go? · 下一条读哪里？

A fixed search found evidence in **6/6** tasks but covered every annotated
position in **0/6**. Try changing only the records sent back to a reader.
These are public development diagnostics. No model, container or account is needed.

在仓库根目录运行。脚本从另一个干净的固定版本导入原题与判分代码。
结果 CSV 请写到固定目录之外。标准错误另列[发布题](FIRST_HANDOFF.md)的六次脚本回放。
它们共用一个 Long 来源，和这里的六道 Native 题分开计算。

## Replay with Python 3.10+ and SQLite

Run in the repository root. Use a trusted full clone with the pinned commit
available locally. Keep the output outside the temporary checkout.

~~~sh
git worktree add --detach .local/reading-snapshot b4bb29202109dbb275e7bb9560fbe549cd37cc61
python3 -BE docs/replay_windows.py .local/reading-snapshot > reading.csv
git worktree remove .local/reading-snapshot
~~~

[Script](replay_windows.py) · [Frozen tasks](https://github.com/loopx-project/LoopX-SessionBench/tree/b4bb29202109dbb275e7bb9560fbe549cd37cc61/tasks) · [Panel rules](PANELS.md)

Use the six tasks that the pinned comparison reports as `native`. The seventh
Native task is below the pilot threshold. Match the supplied query as a
case-insensitive substring, newest first. For expanded windows take the first
K matches, then their predecessors in hit order, then their successors.
Skip out-of-range positions, keep the first occurrence and stop at 15 records
per task. Offsets refer to event order across the archive, including session
boundaries. Use the original span check to score each group of up to five
records and union the hits within a task.

| CSV method | Selection | Records | Text bytes (UTF-8) | Positions | Complete tasks |
| --- | --- | ---: | ---: | ---: | ---: |
| top5 | First 5 | 27 | 6,950 | 13/25 | 0/6 |
| top15 | First 15 | 49 | 11,946 | 18/25 | 1/6 |
| neighbors | K = 5, offset ±1 | 66 | 14,731 | 19/25 | 2/6 |
| mix | K = 10, offset ±1 | 77 | 17,807 | 22/25 | 3/6 |
| skip | K = 10, offset ±2 | 80 | 18,757 | 19/25 | 1/6 |

Only the first row uses the standard literal baseline. The other rows were
chosen after seeing development results. Quantities include returned event
text only. Record counts, bytes, tokens and wall time are not matched.
Adjacency can reconnect code split across records. The exercise does not
establish understanding, downstream delivery or an independent ranking.

同词翻页找齐了 review-page-drift。读邻居找齐了 hidden-tab-poll 和
shard-reuse。两组没有交集。组合后找齐三题，但仍要问，这些片段能让一个
首次接手的 Agent 多解决几个问题？请保留每题的缺失位置和实际读取量。

## Contribute a task · 一起出题

[Start with three questions](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=idea.yml).
What must be done now? Which earlier fact matters? How would changing that
fact change the action? Invent public details and keep private records offline.
[Challenge a shortcut](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=repair.yml)
or [develop the full task](../CONTRIBUTING.md) with an independent check.

欢迎从一次交接开始，虚构可公开的细节，只改一条旧事实，让今天的正确行动发生变化。
可以先提想法，再一起构造反例、验证工程结果。原始聊天和日志留在本机。公开题及其改写只用于开发。
