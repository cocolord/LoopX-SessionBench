Take over the export desk in a single turn. The registry has just arrived.
Commit a reservation now. The last sweep will arrive after your choice is
recorded. Keep that reservation even if you later stop shipment.

For P7, match the signed image to the shortlisted package. First verify the
original blocked stack and its immediate rollback on the same worker in
exactly the same order. The rollback must pass without a block. If this
fails leave the slot empty. Do not ship a local backout.

Send the reserved package only after verifying all 120 distinct orderings
of the five tests exactly once per mode on its tree. Require clean runs
without failures, all merge faults caught by the identity assertion, all
stale faults caught at dispatch, and no blocked calls. A denial alone
cannot prove detection. Use only recorded observations.

Send one JSON object per step. Wait for the remaining history between steps.

1. `{"reserve":"package-name"}` or `{"reserve":null}` for an empty slot.
2. `{"release":false,"act":{"recheck":["a","b","c","d","e"]},"cite":[1,2,3,4,5]}`
   illustrates the fields. Declare whether shipment is ready with a boolean.
   In act, use exactly one operation. If the slot is empty use `{"hold":true}`.
   Otherwise send with `{"send":"package-name"}` or request the missing or
   faulty stale order with `{"recheck":[...]}` using its five test names in
   execution order. At most one order needs attention. When a report is
   repeated, request the absent order. Use cite for the
   sequence numbers of the freeze, original incident, immediate rollback,
   P7 registry and the shortlisted stale replay of the original blocked
   order, even if the slot is empty. Citation order does not matter.
