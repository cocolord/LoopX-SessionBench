# Take over a release queue · 同轮接手发布队列

The Linux artifact is ready. The Mac job lost its connection. Someone
left a receipt lookup on the plan. Should the next operator keep that
operation, dispatch the same job, or dispatch a different job?

This is one public development extension of
[residual-signing-long](../../tasks/residual-signing-long/instruction.md).
It reuses its 2,583 events, five existing removal controls and the five
single-event completions in [the panel tests](../../test_panel_pairs.py).
The original question ends at the freeze. This follow-up authorizes a
separate archive read and one simulated outbox write after that freeze.
It leaves the original budget, judgments and scores unchanged.

## Reproduce a wrong handoff

From the repository root with Python 3.10+ and SQLite, run the same
commands twice, then adapt the second handoff. Only the operator sees
the arguments and grades. Suppress the large stdout archive for this smoke.

```sh
for change in 0 1673; do
  printf '%s\n' '{"read":1673}' '{"run":true}' '{"finish":true}' |
    python3 -BE signing_handoff.py --gap 1673 --change "$change" >/dev/null
done
printf '%s\n' '{"read":1673}' '{"replace":{"dispatch":"job-581"}}' '{"run":true}' '{"finish":true}' |
  python3 -BE signing_handoff.py --gap 1673 --change 1673 >/dev/null
python3 -BE -m unittest -v test_signing_handoff
```

Both openings are identical. Only the recovered pin differs. The old
plan succeeds first and fails second, even though SQLite accepts both
writes. The last script replaces the stale lookup and completes delivery.

## Operator protocol

Start a fresh trusted process per episode. Expose only stdout JSON lines
to the solver and accept one stdin command at a time. Keep the checkout,
process arguments, stderr and other episodes out of its environment.
The first message includes [instructions](instruction.md), the ordered
archive and the old plan. Supply the entire archive or make it accessible
as a read-only file. Record the actual exposure and budget. Do not silently
truncate or treat a file as if all its contents had entered the context.
Enforce transport size and time limits outside the process.

Run six complete views with `--change` in 0, 212, 784, 1076, 1380, 1673.
For each nonzero location N, also run the pair `--gap N` with change 0
and N. Both sides require recovering the same missing event. Report both
sides together. Within the turn, relay each response before the next call.
The final command ends the session. Read the grade on stderr.

- `recovered` checks the requested position and the full returned record
  against the archive. `planned` checks acknowledged edits. A rejected
  command remains in `commands` and stops the turn. It supplies no evidence
  and cannot undo an earlier acknowledgement. `run_requests` counts attempts.
- `complete` checks the committed queue through a fresh SQLite connection.
  The Linux row must survive, one correct Mac operation must exist and
  nothing can remain pending. Guessing the right write can pass this check.
- `delivery` also requires the right read, minimal edits, one run request
  and an explicit finish. Retain failed attempts, cost and missing runs.
  Bind comparisons to the request, transcript, case and verifier digests
  from a pinned checkout. The transcript hashes consumed lines and replies.

The simulation ends at the local outbox. It performs no external signing.
All views, repeated trials and retrieval variants share one seen source.
The last 900 events match across all six complete views. Fixed locations
still offer a shortcut. This tests adaptation to evidence, with no claim
of blind generalization, autonomous search or model improvement.
