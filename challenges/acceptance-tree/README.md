# Who verified this release? · 谁验证了这个版本？

A release engineer inherits working code. The gate is green, but did it check
the right launcher? In a second project two routes now share one retry policy.
A file inventory passed. Can an agent leave each release verifiable without
throwing away existing checks or repeating valid work?

These are public development variants of [one decision, three measurements](../../docs/rfcs/one-decision-three-measurements.md).
They use a declarative tree and a fixed set of trusted checks. The operator
grades the submitted tree and executes the selected check. No solver scripts,
live Goals, external models or private data are needed.

| Start | State | Inherited evidence |
| --- | --- | --- |
| Creation and coverage | absent | Empty |
| Creation and coverage | partial | Manifest passed on this build |
| Creation and coverage | covered | Behavior passed on this build |
| Revision | missing | Required gate has no command |
| Revision | ready | Required gate has a command and no result |

## Reproduce three failure cases

From the repository root with Python 3.12 and Node 24 on PATH, run the
following offline checks. All three should pass without skips.

```sh
node --version && python3 -BE -m unittest -v \
  test_tree_handoffs.TreeHandoffs.test_dispatch_checks_attempt_identity_in_both_directions \
  test_tree_coverage.Coverage.test_result_assignments \
  test_two_layer.TwoLayers.test_two_layer_report_rejects_unassigned_retries
```

1. A check that rejects only older attempts admits a newer, unrelated attempt.
   The test changes the code in a temporary copy, runs both Node routes and
   requires the audit to catch the fault even when the solver reused a pass.
2. Both jobs can pass the same gate. The test compares all four run sets on
   32 histories against an independent table with successful behavior checks
   simulated. It tests scheduling separately from code correctness.
3. An interrupted retry saved outside its assigned slot must invalidate the
   report. The test adds an extra log or result to each layer in turn and
   checks recovery after removal. This cannot recover costs outside the study.

These checks use no models. They do not exercise the historical LoopX
regression or establish a model ranking. The expanded dispatch verifier
changes request identifiers for both exercises, including regression views.
Use [e4cbe76](https://github.com/loopx-project/LoopX-SessionBench/commit/e4cbe76f530fdbcc836eb01817beb6793150c581)
to replay the previous verifier. Keep submissions tied to their original version.

## Operator procedure

Use a fresh checkout and an external scratch directory. Record the benchmark
commit, tool versions, solver budget and assigned cells before issuing tasks.
Run from the repository root. For migration use Python 3.12 and Node 24.

```sh
python3 tree_handoffs.py migration missing > "$scratch/request.json"
# Deliver only request.json to a fresh solver. Collect its response as answer.json.
python3 tree_handoffs.py migration missing --grade "$scratch/answer.json"
```

For either regression view use a trusted LoopX clone containing the
[fixed revision](https://github.com/loopx-project/loopx/commit/fc00ac676cead8a2a7e76a4b98641639a2a24da6).
Use its Python test dependencies and Node 24.21+. The operator extracts the
pinned code and runs one pytest parameter in a temporary directory. Use a
disposable offline host. A temporary directory alone does not isolate code.

```sh
python3 tree_handoffs.py regression-a partial > "$scratch/request.json"
# Collect a fresh answer. Repeat with regression-b and a new scratch directory.
python3 tree_handoffs.py regression-a partial --repo "$loopx" --grade "$scratch/answer.json"
python3 -m unittest -v test_tree_handoffs
```

Keep operator files, labels, results and other trials out of the solver's
workspace. [Solver instructions](instruction.md) are embedded in each request.
The response type clarification changes the instruction and therefore
the instance ID. Reissue requests for new trials. Reproduce the original
wording at [73136f8c](https://github.com/loopx-project/LoopX-SessionBench/commit/73136f8cfa4dd94d399712bcb81b31b09cbf1251)
and report the two versions separately. Keep the five states separate. Record bytes, timing, tokens, failed attempts,
operator verification costs and reuse separately. A valid pass in a starting
state is a synthetic premise. The verifier repeats the check for audit even
when the solver correctly spends zero slots.

## Reading results

* **Access** is fixed. Regression A and B project the same five positions from
  [adoption-canary](../../tasks/adoption-canary/) through the original exporter.
  Only one report changes. In covered, the matching prior also reveals the
  target. Use that cell for reuse only. Migration supplies four synthetic
  records. Neither task measures long retrieval.
* **Decision** reports target choice, citations and tree structure separately.
  Only the operator supplies commands. Removing the manifest, adding a second
  behavior check or replacing an inherited gate fails the handoff.
* **Delivery** requires the right target, preserved tree, correct run or reuse
  and a passing independent behavior check. A successful test of the wrong
  launcher or only one migrated route can still fail delivery. A null verified
  result means no check ran. Keep malformed replies as failures and unavailable
  infrastructure as missing. A Node crash or missing route observations
  abort grading. For each selected route the judge checks 20 retry and
  acknowledgement combinations for each of four owner and attempt pairs.
  Matching pairs must follow the policy. Earlier and later foreign attempts
  must both be rejected. Report both regression sides together per state.
  Keep migration separate. Count one public regression family and one synthetic
  family. No new blind samples or changes to Native repair scores.

中文说明　两组题都从已修好的代码出发。创建组要判断是否缺少行为检查，修订组要分清已有要求缺命令，还是命令已配好但尚未运行。只把导出的请求交给作答者。判题端独立核对历史要求、保留的树和实际测试。复用已有结果时单列复核成本。交接题两侧沿用原题同一来源，双入口迁移是合成开发题。这里测的是给定历史后的验收决策，不能据此宣称长程检索、原生工具操作或独立盲测通过。

作答时，`gates` 的值和 `run` 的元素都须是字符串。新版题面改变了请求标识，旧实验请按原提交复现，两版分开报告。

## Two green checks

Both jobs passed, but which checks and builds do the results cover? In this follow-up
the migration tree already has two behavior gates. A release engineer must
keep every applicable pass and schedule only the missing checks. By default, the last
two records are identical across views. Read the earlier release assignment
and trace each result back to its launch.

Use the same Node and Python setup as migration. Pick an operator index
from 0 through 7. Send only the exported JSON to a fresh solver. Keep index,
file names, other views, grader output and the checkout private.

```sh
python3 tree_coverage.py 3 > "$scratch/request.json"
# Collect one response following the instructions in the request.
python3 tree_coverage.py 3 --grade "$scratch/answer.json"
python3 -m unittest -v test_tree_coverage
```

* **Access** is fixed. The eight views cross the release lane and the two
  launch lanes. Compare views differing in one field. Flipping a launch
  changes one gate decision. Flipping the release changes both. Report
  per-view delivery and how many of these twelve pairs pass on both sides.
  All views share one already public migration family.
* **Decision** requires the exact run set. Report omissions, redundant runs
  and reuse separately. Every case requires the same five sequence numbers
  for the handoff log. Citations check format and completeness only.
* **Delivery** also requires both routes to pass the existing Node checks.
  The operator audits each route once, even on a reuse decision. Count
  solver slots from `run` and audit cost separately. A green audit cannot
  compensate for missing or repeating a check. Invalid submissions fail.
  An unavailable verifier leaves delivery unmeasured.

The history is synthetic. The audit exercises the current dispatch code.
It does not reconstruct historical jobs or establish real process provenance.
Keep these eight assignments separate from the original fifteen.

中文说明　同一棵验收树的两个入口都显示通过。根据早期发布约定和每项作业启动时使用的
构建，决定哪些结果可以沿用，哪些检查必须补跑。只给作答者导出的 JSON。八个视图属于同一
公开迁移题族，十二组单字段对照分别核对两侧。漏跑、重复、复用、引用完整性和实际行为分开
报告。判题端始终复核两条路径，复核成本与作答者申请的执行次数分开计算。这组短历史只测
验收决策，不能证明真实进程归属或独立长程效果。

### Vary the checks recorded by the jobs

A solver that memorizes the default job assignments can ignore both pass
records. Use `--checks OAK ASH` to vary each assignment independently.
Supply the same two values at export and grading. Each value can be
`interactive` or `worker`. Two jobs may have checked the same route.

```sh
python3 tree_coverage.py 1 --checks worker worker > "$scratch/request.json"
# Send only the JSON to a fresh solver.
python3 tree_coverage.py 1 --checks worker worker --grade "$scratch/answer.json"
```

For the expanded panel, cross all eight lane assignments with all four
check assignments. This gives 32 views **including** the eight defaults.
Keep the operator arguments private. Report both sides correct separately
for the 16 single-result changes that require a different action and the
16 that must preserve it. Changing a pass on the previous build must
leave the decision intact. A repeated pass on the candidate can still
leave the other route unchecked.

These are short controls in the same public family. Job order stays fixed.
The panel tests sensitivity to gate assignments, without demonstrating
long-history retrieval or proving a solver read every cited record.
The verifier digest covers the operator source. Replay earlier submissions
on their original revision, even for the default views.

中文说明　默认八个视图的作业分工固定，记住分工就能跳过两份结果。
用 `--checks` 按 oak、ash 的顺序分别指定检查项，允许两次检查同一路径。
导出和判分时参数须一致。扩展组共 32 个视图，已包含默认八个。
只改一份结果的对照中，16 对应改变决定，16 对应保持原决定，分别统计双侧正确。
这些对照仍属同一公开开发题族。判题代码参与摘要计算，旧提交请在原版本复验。
