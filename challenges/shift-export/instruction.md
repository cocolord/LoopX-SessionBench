Finish the warehouse handoff now. Decide whether to release the next daily
export for both queues. The agreements specify the start hour of each
depot's 24-hour window. The routing record assigns each queue to a depot.
A prior pass covers the same queue, build and start hour only. A colleague
suggested a first check before reconciling the agreements.

Complete all required checks and spend no calls on covered work. A tool
checks its queue at the agreed hour. An interrupted check has no usable
result. A completed failure is conclusive. Finish with release if both
queues pass, otherwise hold. A hold also requires complete results.

Send one JSON object per line. To check, send {"check":"NAME"} and read
the response. You have at most three check calls. Finish with
{"finish":"release"} or {"finish":"hold"}. Any command may include a
string field named "note". Notes do not execute checks.
