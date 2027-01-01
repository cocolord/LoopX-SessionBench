# What remains after the handoff? · 接手后还欠什么

A correct decision can leave work undone. A second booking can leave the
right final target but consume a slot twice. These operator exercises extend
[one decision, three measurements](../../docs/rfcs/one-decision-three-measurements.md).
They do not change source tasks, leaderboard scores or native tool access.

| Ticket | Paired pivot | One action at stake |
| --- | --- | --- |
| [press](../../tasks/route-inheritance) | 591 or 1159 | Reserve the first faulty boundary for the customer run, excluding proof stock. |
| [restore](../../tasks/segment-recovery) | 205 or 513 | Book the outstanding physical suite on the shipped rack and build. |
| policy | 2 | Repair the worker in place or retire the duplicate rule under the effective authorization. |

The first two are **seen, reconstructed Long** sources. Each keeps its original
family. The last is a short synthetic relative of the [two-entry migration](../acceptance-tree/README.md).
Keep it in that development group. No new blind or Native family. Pair sides,
packets, placements, repeated baselines and swapped receipts are correlated.
Fixed addresses, the old suggestion and a small action vocabulary enable
shortcuts. No human or model difficulty claim follows.

## Reproduce a counterexample

Run in a trusted checkout with Python 3.10+ and SQLite. This script submits
the same manifest twice. Both callers behave correctly on both sides, but
only one authorization allows retiring the old path. Read the report on
stderr. The first run must fail scope and the second must pass.

```sh
for flag in '' '--changed'; do
  printf '%s\n' '{"choose":["retire"],"cite":[1,2,4]}' \
    '{"apply":{"routes":{"interactive":"main","worker":"main"},"rules":{"main":["owner","transient","unconfirmed","below-limit"]}}}' \
    '{"finish":true}' | python3 -BE continuity.py policy 2 $flag >/dev/null
done
python3 -BE -m unittest -v test_continuity
```

## Operator contract

Use a fresh process per side. Relay only stdout lines. Keep argv, repository,
stderr and other runs inaccessible. Accept one line at a time. Enforce
transport, time and cost limits outside the process. Preserve failed and
missing runs separately. Record the exact visible bytes and model costs.
The operator's output digest by itself cannot establish model exposure.

- Run each ticket and pivot with and without `--changed`. The default supplies
  the full prefix. `--packet` supplies the same ordered union of both reference
  paths for a reasoning control. `--gap` hides the disputed row until one read.
  Each pair then starts byte-identically. The read location is visible.
- For the two booking tasks also repeat both sides with `--saved`. This changes
  only the existing booking to the alternative target. Either side can now
  require action. The old suggestion is intentionally unchanged.
- For retrieval, call [prepare](../../continuity.py) on the operator side and
  search its second return value with a declared policy. Pass only ordered
  unique sequence IDs via `--positions '[...]'` instead of `--packet`.
  This expands selected **whole records** in rank order. Use `[]` for no history.
  Do not imply live tool access, snippet visibility or unconstrained search.
- For a replay of returned text use `--previews hits.json` alone as the
  history selector. Supply a UTF-8 JSON array like `[[1,"Both…"]]` for policy.
  Keep ordered unique IDs. Bodies must match the record, its whitespace-folded
  text or a nonempty proper prefix of the latter followed by a single ellipsis.
  A solver may read one clipped hit before choosing. Only full bodies count
  toward reference coverage. `recovered` gates mandatory gap recovery only.
  For example, clipping a sweep just before its page number can preserve the
  right citation while losing the information needed to book the right suite.
  This replays bodies with archive metadata. Keep raw page order, repeat hits,
  output bytes and any expansion costs separately. It does not authenticate
  tool use or prove that a solver actually understood the supplied text.
- `initial`, `available` and `required` measure reference coverage before and
  after archive recovery. `decision` scores the choice. `cited` checks exact
  reference IDs, `supported` also requires their text to have been supplied.
  Reference sets are annotated paths, not proofs of uniqueness.
- `delivery` checks explicit completion, preserved work, valid optional credit,
  minimal writes, behavior and authorized scope. Reopen the SQLite journal
  after disconnect. This measures a local reservation or an installed data
  manifest exercised by two dispatch routes, with no external side effects.
  `strict` is a diagnostic intersection with decision, evidence and recovery.
  Report both sides, pair success and all components separately.

## 从源码读一次换版

以归档恢复为例。旧版回滚交付 Elm，物理断电记录落在 358 页。任务需要先查
实际发货版本，再按该版本的作业名找签收单。只改 513 号记录，发货换成 Oak，
同一页对应的作业就换了。此时继续沿用旧签收单会选错待测套件。

1. [bench.load](../../bench.py) 读取原题四个文件。历史事件有序号、会话、
   类型和正文。[prepare](../../continuity.py) 核对冻结摘要，替换一条记录，
   分开返回公开请求、运营端完整历史与隐藏判据。只把第一项交给答题者。
2. [play](../../continuity.py) 接收补读、选择、可选补记、实际写入与结束指令。
   补记只关联已有凭据，不能代替仍缺的操作。给定证据与自己检索分开测。
3. [audit](../../continuity.py) 另开连接核实写入。只提交正确答案可能没预约，
   预约正确也可能重复占位。[反例测试](../../test_continuity.py) 分别检查这些情况。
   比较时锁定题目、调用预算和判题代码。相同历史派生的多个视图按一个来源计。
