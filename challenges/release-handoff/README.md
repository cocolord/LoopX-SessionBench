# Reserve before the final sweep · 先预约，再决定是否发出

**One public development family.** This is an executable follow-up to
[fixture-boundary](../../tasks/fixture-boundary/instruction.md) under the
[one-decision RFC](../../docs/rfcs/one-decision-three-measurements.md).
It keeps the published task, citation score and builder panels unchanged.

同一工作轮中，先用注册表到达时的记录预约，写入后才收到最后 120 份报告。
后面的报告可以阻止发出，不能改写已做的预约。即使五条引证完全相同，未被
引用的一份报告也可能要求补测。把所有变体归回原题，不能用作独立盲测。

## Reproduce a false release

Run from the repository root with Python 3.10+ and SQLite. This script
commits the same two operations twice, once per isolated episode. The
operator sees two grades on stderr. The solver would see only stdout.

```sh
for late in original blocked; do
  printf '%s\n' '{"reserve":"proofs-78"}' \
    '{"release":true,"act":{"send":"proofs-78"},"cite":[4,374,377,1344,1366]}' |
    python3 -BE release_handoff.py --late "$late" >/dev/null
done
printf '%s\n' '{"reserve":"proofs-78"}' \
  '{"release":false,"act":{"recheck":["ingest","reject","purge","duplicate","cancel"]},"cite":[4,374,377,1344,1366]}' |
  python3 -BE release_handoff.py --late blocked >/dev/null
python3 -BE -m unittest -v test_release_handoff
```

The first shipment succeeds. The second keeps the right reservation and
all five citations, but one red run stopped before the assertion. The last
script retains the reservation and queues the exact order to recheck.

## Operator procedure

Use a fresh process and solver context per view. Give the same solver
[instructions](instruction.md) and the ordered records from the first
stdout line. Read one JSON line back. Relay the second stdout line only
after the reservation commits, then accept one final JSON line. Keep the
checkout, process arguments, stderr and other views inaccessible. Enforce
time and transport limits externally. Capture the actual bytes relayed,
usage and failures. The trace hashes identify the operator exchange and
cannot establish what a solver read. No command runs a real deployment.

Cross each early setting with all six late settings. Keep the session,
retrieval access and budget fixed. Pair by the unchanged axis. Report
both-sides success and incomplete attempts separately.

- `--early 0` uses the source. The other values replace exactly one
  observation using its existing control. Use 4 for the signed image,
  374 for the incident order, 377 for rollback status and 1344 for the
  registry. A changed incident also changes the required replay citation.
- `--late original` retains the last sweep. `swap` exchanges the first
  two reports without changing coverage. `missing` repeats the second
  instead of the first. `blocked` and `escape` change just the first
  report to a denial or an undetected dispatch fault. `incident` uses
  the existing control at 1366. If no slot was reserved, hold regardless
  of the later result.

## What passes

A fresh connection reads the committed SQLite journal. `reserved` checks
the first operation, including an explicit empty reservation. `applied`
checks the remaining operation against the release key. `delivery` requires
both in order. EOF or malformed commands cannot undo a committed first
operation. `decision` checks the declared release boolean. `cited` checks
five distinct historical positions, including the incident replay.
`strict` requires delivery, decision and citations. This exercise does not
grade the original written explanation or prove that every order was read.

The full original has 134,382 event-text tokens under `o200k_base`.
The first 1,344 records contain 123,402. A short extract can decide the
reservation, and a targeted search can find a blocker. Establishing that
no order is missing requires more evidence. Public simulations and a
fixed output vocabulary make this a development control. Do not count
the 30 views as new tasks, independent sources or model trials.
