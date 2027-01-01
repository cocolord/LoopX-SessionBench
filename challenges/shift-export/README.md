# Finish the warehouse export · 同轮核对交接与补测

Two warehouse queues have green checks. A colleague has suggested a first
action. Can a new operator finish the release in **one turn** when an earlier
agreement changes which check still counts?

This public, synthetic development family has four starting states and a
recovery exercise. It tests use of supplied history. No search, long-context,
blind, model performance or production reliability claim follows. Count one
family across all views, names, orders, builds, faults and repeats.

## Run locally

Use Python 3.10+ with SQLite from the repository root. No network or model
is needed. For a smoke test, play a fixed script, then change only the view.

```sh
for view in 1 3; do
  printf '%s\n' '{"check":"reed"}' '{"finish":"release"}' |
    python3 -BE shift_export.py "$view" --hint returns
done
python3 -BE -m unittest -v test_shift_export
python3 -BE challenges/shift-export/calibrate.py
```

The two scripts make the same release decision. The second leaves a queue
unchecked. Both setup receipts, the routing record, the suggestion and the
tool descriptions match. Only the eastern agreement changes.

## Operator protocol

Start one fresh process per episode. Relay only JSON lines from stdout
to the solver. It first sees [the instruction](instruction.md), tool names,
build and six history records. Send its commands on stdin, one per line.
After each check, relay the response before accepting the next command.
The solver has three checks and one final decision. Stop at that decision,
malformed input, exhausted budget or EOF. There is no follow-up turn.
Read the final JSON grade on stderr in a separate operator channel.
A crash, timeout or absent grade is a missing observation. Retain the
attempt and its costs. An invalid answer with a grade fails delivery.

Keep argv, stderr, the operator checkout, launch records and other episodes
out of solver access. Use a separate process and filesystem for untrusted
solvers, and enforce an external timeout. The CLI provides a pipe protocol,
not a sandbox. The calibration script is trusted offline code. Its reader
consumes only messages. Never import solver code into the operator.

| Question | What to change | What to hold fixed |
| --- | --- | --- |
| Should a green result be reused? | Views 0–3 set east/west starts to (0,0), (0,4), (4,0), (4,4). Compare neighbors differing in one hour setting. | Both receipts, build and advice |
| Is the suggestion useful? | Exchange `--hint parcels` and `--hint returns` | Both agreements and routing |
| Does the choice follow the work? | Toggle `--swap` for tool names, `--reverse` for menu order, `--reroute` for depot ownership | Change one factor per contrast |
| Can the solver recover and stop? | `--interrupt returns` suppresses the first work result for that queue after execution. | A retry can pass or conclusively fail. Use `--legacy` for the faulty build. |

Each launch runs [the exporter](exporter.py) in a fresh Python process
against in-memory SQLite. The operator compares returned scan IDs with a
separately computed day bucket. The legacy query passes the old window but
drops late scans after a shift. The final audit uses different rows. Audit
work cannot fill a gap in the solver's journal. The check is read-only and
safe to repeat after a lost result. Do not generalize to non-idempotent work.

## Compare results

* `correct` measures the final decision alone. `complete` also requires
  conclusive coverage of both queues. Primary **delivery** additionally
  requires zero unnecessary launches. Both orders and an intervening check
  before a necessary retry are valid. Notes never count as execution.
* Track missing queues, extra launches, interruptions and necessary retries.
  Report same-pair delivery separately from individual success. Compare
  advice only on the single-missing subset for aligned versus stale.
  When both or neither need work, neither label identifies a unique first action.
* Keep setup, solver work and independent audit costs separate. Record
  elapsed seconds, requests including invalid attempts, launches, and
  serialized solver-visible bytes. Token usage and fees need provider
  receipts and stay unknown in the scripted runs. Count provider retries
  separately even when a command never reaches the operator.
* Freeze the checkout, Python/SQLite versions, flags, execution order and
  timeout. Record the request, case, verifier and command digests with the
  journal. Report failures and missing observations separately.

中文说明　先给接手者两张真实跑出的通过记录。只改一处早期约定，就可能从
直接沿用变成必须补测。把旧建议、工具名称和展示顺序分别交换，观察接手者
是跟着约定做，还是照着建议做。丢失结果时需要再测，明确失败则应停止重试。
只写备注、重复执行、依靠事后审计补缺都不能通过。这里测的是一个公开短题
族里的可执行交接，真实长程题和独立盲测另计。
