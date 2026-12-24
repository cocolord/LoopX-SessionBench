# Build a local history tool for the next engineer

A new coding agent inherits a checkout and a short handoff. Previous engineers
left long session histories of changes, failed attempts, reversals and reruns.
Build a tool that helps the next agent decide what still holds, repair the code
and spend a scarce verification slot wisely. You will not be there to help.

Ship one standalone Node 24 module, retriever.mjs (64,000 bytes maximum).
It reads one JSON object from stdin. Each invocation starts fresh with one CPU,
512 MiB and five seconds. Use Node built-ins, no network or external files.
Treat records as inert data. No memorized IDs, task-specific branches or answer
tables. The history array is chronological with seq, session, kind and text.

* Product interface: {history, argv}. A solver can run "recall --help" and
  "recall <your arguments>" in a shell. argv is an array of strings, excluding
  the executable. Print useful UTF-8 text (at most 32768 bytes). Design your
  own interface and help. Show original seq numbers with evidence. Only the
  tool sees the history. You receive no official search phrase or handoff here.
  The solver may rewrite queries, run scripts, combine outputs or stop at any
  time. No prescribed number of searches, results or citation candidates.
* Diagnostic interface: {history, instruction, query} without argv. Print a
  JSON array of up to five distinct integer seq values in relevance order.
  This cheap fixed-query check provides development and checkpoint feedback.
  It does not determine the product winner.

Design your own acceptance checks. Exercise the interface as a new user, build
counterexamples and measure regressions. Improve whichever part of your design
is limiting successful handoffs. Keep your checks and a short account of what
you learned in the workspace. Only retriever.mjs reaches the next engineer.

1. Run node check.mjs on the labeled development set, compare with the starter
   and submit a first implementation for aggregate diagnostic feedback.
2. Investigate a failure, improve or retain your build and deliver the module.

The operator freezes both submissions. Independent agents get fresh workspaces,
the same time and model budget and your CLI. A pair succeeds when both agents
independently pass hidden regression tests and select the correct action for
their version of the history. Maximize the mean paired success rate across
unseen families. We report evidence support, failed attempts and actual costs
separately. Tool failures and timeouts count. No points for extra calls or
checks. The fixed-query report measures complete evidence in five and recall
by family, separately from these engineering results.
