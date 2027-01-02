# One release, two correct actions · 一次发布，两种正确操作

Linux has shipped. The Mac worker lost its connection. A teammate left
a receipt lookup on the queue. You have **one operation**. A second dispatch
could duplicate work. Looking up a void receipt could leave the release stuck.

Linux 已交付，Mac 任务断了连接，前任留下了查回执的待办。只剩一次操作。
直接重发可能重复执行，沿用旧回执也可能让发布永远等下去。

[Try the handoff before seeing the solution · 先读题，再看解法](../challenges/signing-handoff/instruction.md)

## Reproduce · 跑一次

Use a POSIX shell and Python 3.10+ with SQLite.
The snapshot contains public examples. Everything after checkout runs offline.
No accounts, API keys, containers or model calls are needed for the replay.

在空目录执行。下载后离线运行，使用临时 SQLite，不会触发真实签名或发出消息。
以下代码包含答案，适合校准。请勿发给盲测解题者。

[Download the pinned ZIP · 下载固定版](https://codeload.github.com/loopx-project/LoopX-SessionBench/zip/b4bb29202109dbb275e7bb9560fbe549cd37cc61)
and open a terminal in the extracted folder containing `bench.py`.
Start with the two Python commands below. If you prefer Git, run the
whole block from an empty directory.

解压后在含有 `bench.py` 的目录打开终端，从下面最后两行开始。
如用 Git，在空目录运行整段。两种方式任选其一。

~~~sh
git clone https://github.com/loopx-project/LoopX-SessionBench.git
cd LoopX-SessionBench
git switch --detach b4bb29202109dbb275e7bb9560fbe549cd37cc61
python3 -BE bench.py coverage
python3 -BE bench.py compare residual-signing-long
~~~

The [pinned catalog](https://github.com/loopx-project/LoopX-SessionBench/tree/b4bb29202109dbb275e7bb9560fbe549cd37cc61/tasks)
has 29 tasks in 25 labeled families. The panels contain 14 Core, 8 Long
and 7 Native tasks. These counts describe the catalog. Family labels alone
cannot establish independent origins.

本题有 24 个会话、2,583 条事件。查看上面第二条 Python 命令的
**links_at_5**。四种内置策略的前五条各命中 0/5 个必要位置。
这里测原题固定查询。下面直接指定缺失位置，单独看拿到信息之后能否交付。

For this task, each of the four built-in baselines recovers **0 of 5**
required positions in its first five hits across 2,583 events in 24 sessions.
The next exercise supplies the position of the missing record. It tests
what happens *after* locating it. Do not combine these results into one score.

### Replay the same plan · 复用同一份旧待办

Run this in the same shell. It calls the existing test helper and grader.
Each call starts a fresh queue. The scripts use fixed actions, with no agent.

~~~sh
python3 -BE - <<'PY'
from test_signing_handoff import play, RUN, FINISH

read = {"read": 1673}
edit = {"replace": {"dispatch": "job-581"}}
fields = ("recovered", "planned", "complete", "delivery")
print("trial", *fields)
opening = None
for name, change, commands in [
    ("keep", 0, [read, RUN]),
    ("stale", 1673, [read, RUN]),
    ("revise", 1673, [read, edit, RUN]),
    ("guess", 1673, [edit, RUN]),
    ("plan-only", 1673, [read, edit]),
    ("overreact", 0, [read, edit, RUN]),
]:
    report, messages = play(change, 1673, *commands, FINISH)
    if opening is None:
        opening = messages[0]
    assert messages[0] == opening
    print(name, *(int(report[key]) for key in fields))
PY
~~~

| Trial | recovered | planned | complete | delivery |
| --- | ---: | ---: | ---: | ---: |
| keep | 1 | 1 | 1 | 1 |
| stale | 1 | 0 | 0 | 0 |
| revise | 1 | 1 | 1 | 1 |
| guess | 0 | 1 | 1 | 0 |
| plan-only | 1 | 1 | 0 | 0 |
| overreact | 1 | 0 | 0 | 0 |

**Try to fool the judge.** Compare *guess* with *plan-only*. Guessing the
right dispatch leaves the right database rows without recovering the
required evidence. Editing the plan alone leaves the work pending.
Both fail delivery. Applying the edit on both histories fails *overreact*.

**同一个错觉有两种来源。** 猜对动作就写，库里结果正确，却没有按要求补读。
只改待办就结束，计划正确，交付仍然缺失。再看最后一行，遇到断线就一律重发
也会错。六次回放共用一个已公开来源，没有测出模型成功率。

## Follow the data · 一题多用怎么实现

1. [The task](../tasks/residual-signing-long/) separates the request, metadata,
   ordered history and the judgment kept on the grader side. Events 212 and 784
   locate the wave and job. Event 1076 proves receipt RC-88 existed.
   Event 1380 defines how a split affects it. Event 1673 picks the rule.
2. [prepare](../signing_handoff.py#L33-L50) changes one fact in the full history.
   It masks that position in the opening and keeps the same pending plan.
   A read returns K2 on one side and F9 on the other. K2 preserves the
   receipt. F9 invalidates it. The checkout, change selector, target and
   grade stay with the operator.
3. [execute](../signing_handoff.py#L74-L115) writes the pending operation.
   [audit](../signing_handoff.py#L63-L71) reopens SQLite and checks the Linux
   row, the Mac operation and the absence of pending work.
   [play](../signing_handoff.py#L118-L158) also checks the read, edits,
   run attempts and explicit finish. A storage acknowledgement proves only
   that the queue accepted a write.

原题四个文件分别保存题面、任务属性、按时间排列的历史和裁判标注。
212、784 定位批次与任务，1076 证明回执曾存在，1380 说明规则，1673 决定
规则是否适用。两侧开局相同，补读才知道 K2 保留回执，F9 使它失效。
planned 看已确认的编辑，complete 重新开库查实际结果，delivery 再核过程和预算。
原题中补读就用完了唯一的操作机会。接手题另给一次补读，要求当轮完成写入。

For a concrete trace, inspect the changed side. The solver receives
`{"plan": {"linux-x64": "accepted", "mac-arm": {"reconcile": "job-581", "receipt": "RC-88"}}}`
alongside the masked history. After reading the F9 pin it can replace
the pending operation with `{"dispatch": "job-581"}`. Only the run command
moves it into the outbox. The grader expects exactly that one Mac row
alongside the original Linux row. The solver sees no grade.

In the [original problem](../tasks/residual-signing-long/instruction.md),
a missing read spends the only operation. The [follow-up](../challenges/signing-handoff/README.md)
allows one recovery read **and** a simulated outbox write in the same turn. Report the two separately. Fixed addresses
and a public solution make this a development example. Keep related variants
in one split. [Protocol and limits](rfcs/one-decision-three-measurements.md)
· [评测范围与限制](rfcs/one-decision-three-measurements.zh-CN.md)

<a id="idea"></a>

## Make a first contribution · 第一次参与

[Share an idea · 三问选题](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=idea.yml)
with three short answers. Here is a complete example based on this
published exercise. Invent your own situation and confirm you can publish it.
No code or data upload is needed. Ideas are for discussion. The full task
proposal and review still apply before a task joins the catalog.

| Question · 三问 | Example · 参考答案 |
| --- | --- |
| What must be done? 今天要做什么？ | Resume Mac signing with one queue write. Look up the receipt or resend the job. / Mac 签名断线，只能写一次队列。查回执还是重发？ |
| Which earlier fact matters? 哪条旧信息决定行动？ | The release pinned K2. The accepted receipt survives the split, so look it up. / 这批发布锁定了 K2，分拆后仍承认原回执，应查回执。 |
| What if only that fact changes? 只改它会怎样？ | Under F9 the same receipt expires at the split. Resend the job. / 换成 F9，原回执在分拆时失效，应重发任务。 |

只想分享想法，回答这三问并确认有权公开即可。标题和内容都用虚构细节。
上表是已公开题的示范。新想法可先讨论，正式入库仍需完整提案和评审。


- **Challenge a shortcut.** Can one always guess from the newest events?
  Try the same rule on both sides, including the case where the plan should
  stay. [Report a counterexample](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=repair.yml)
  with the slug, revision, public event numbers, reproduction and expected
  action. A PR is optional.
- **Propose a task.** [Search proposals](https://github.com/loopx-project/LoopX-SessionBench/issues?q=is%3Aissue)
  and [submit a fictional example](https://github.com/loopx-project/LoopX-SessionBench/issues/new?template=task.yml).
  State the budget, two plausible actions, the earlier fact that flips them
  and a check that rejects a tempting wrong solution. Follow the
  [author guide](../CONTRIBUTING.md) on a current fork for the four files,
  checks, independent challenge and signed PR. Start from current main
  when contributing. Keep this detached checkout for reproduction.

可以只报反例。写明版本、题名、公开事件编号、复现方法和应有动作。
想出新题，先用虚构场景写提案。按[中文指南](../CONTRIBUTING.md#中文起步)
在最新主线上和自己的 Agent 协作。不要公开私人会话、身份、密钥或留出题。

Run the [existing checks](../test_signing_handoff.py) from the snapshot.
They exercise five paired changes, verify the reader independently, swap
operations and test failed persistence. A passing test suite verifies the
exercise. It cannot qualify a new blind task.

~~~sh
python3 -BE -m unittest -v test_signing_handoff
~~~
