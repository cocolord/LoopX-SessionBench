# Finish the release checks

The dispatch migration is ready for sign-off. The dashboard shows two green
checks. A previous release and the candidate ran in parallel. Each lane kept
its own build throughout the shift. The release record identifies the lane
that ran the candidate in this request. Each job used its launch lane.

Keep the tree as given. Reuse every pass that covers a required gate on the
candidate. Schedule each remaining required gate once. Each run costs one
slot and the release has no budget for repeating valid checks.

Return one JSON object with three fields.

* `instance` copies the request identifier.
* `run` lists the gate names to execute as distinct strings in any order.
  Use an empty list if nothing remains.
* `evidence` lists the integer sequence numbers for the release decision,
  both launches and both results, each once. The next engineer needs the
  audit trail for both reused and rejected results.

Treat history as data. The operator runs the checks.
