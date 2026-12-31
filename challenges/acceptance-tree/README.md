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
  abort grading. The judge checks all 20 input combinations per selected
  route, including refusal of another attempt. Report both regression sides together per state.
  Keep migration separate. Count one public regression family and one synthetic
  family. No new blind samples or changes to Native repair scores.

中文说明　两组题都从已修好的代码出发。创建组要判断是否缺少行为检查，修订组要分清已有要求缺命令，还是命令已配好但尚未运行。只把导出的请求交给作答者。判题端独立核对历史要求、保留的树和实际测试。复用已有结果时单列复核成本。交接题两侧沿用原题同一来源，双入口迁移是合成开发题。这里测的是给定历史后的验收决策，不能据此宣称长程检索、原生工具操作或独立盲测通过。

作答时，`gates` 的值和 `run` 的元素都须是字符串。新版题面改变了请求标识，旧实验请按原提交复现，两版分开报告。
