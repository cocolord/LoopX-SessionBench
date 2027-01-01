Take over SDK-418 rc7, production mac-arm, cut 18. Freeze C8 is sealed.
The release desk now authorizes one local outbox operation for that leg.
Leave completed work intact. Keep the pending operation if still valid,
otherwise replace it. Reconcile a surviving receipt, or dispatch the bound
job if it has no surviving submission. Replay traffic is simulated.

If a necessary export is incomplete, first recover that specific record.
One archive read is available solely to fill a gap. It uses no outbox slot.
Finish the work in this turn. There is no later executor.

Send one JSON object per line. Wait for the reply after each command.
Use actual sequence numbers, job keys and receipts in place of examples.

- `{"read":123}` retrieves the full record at a visible sequence number.
- `{"replace":{"dispatch":"job-N"}}` replaces the pending operation.
- `{"replace":{"reconcile":"job-N","receipt":"RC-N"}}` replaces it with a receipt lookup.
- `{"run":true}` writes the pending operation to the local outbox once.
- `{"finish":true}` ends this turn without performing any pending work.

Use at most one read, one edit and one write, in that order if needed.
Finish explicitly. Extra calls, speculative reads and redundant edits count
against delivery. The queue acknowledges storage only. It cannot check
whether your operation matches the historical agreement.
