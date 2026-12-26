# Build a local history tool for the next engineer

Build a tool that helps a fresh agent explore long engineering histories,
understand what changed and why, and carry the work forward without
repeating past mistakes.

The agent inherits a checkout and a short handoff. It may need to trace a
decision across sessions, discover why a fix was rolled back or check which
constraints still apply. Let the agent choose how to investigate. You will
not be there to help.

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
* Only for a preassigned indexed L2 experiment, also handle a build request
  {history, build_index: true, argv: []}. Return a JSON object or array of
  up to 8 MiB within five seconds. Each command in that view gets the same
  snapshot as index alongside history and argv. Preparation time counts.
  Keep ordinary commands usable without an index for the default evaluation.
* Diagnostic interface: {history, instruction, query} without argv. Print a
  JSON array of up to five distinct integer seq values in relevance order.
  This cheap fixed-query check provides development and checkpoint feedback.
  It does not determine the product winner.

Design your own acceptance checks. Exercise the interface as a new user, build
counterexamples and measure regressions. Improve whichever part of your design
is limiting successful handoffs. Keep your checks and a short account of what
you learned in the workspace. Only retriever.mjs reaches the next engineer.

## Submission steps

1. Run node check.mjs on the labeled development set, compare with the starter
   and submit a first implementation for aggregate diagnostic feedback.
2. Investigate a failure, improve or retain your build and deliver the module.

The operator freezes both submissions.

## Evaluation

Fresh agents evaluate the frozen final version in
two independent settings. L1 agents use only your CLI to identify the five
supporting events. L2 agents use the same CLI and a checkout to deliver a
tested repair and choose a CI action. L1 agents never pass answers to L2.
This edition ranks tools by L2 pair success under the same solver budget.
Both histories must yield repairs that pass regression and select the right
CI action in the assigned round. We report L1 evidence completeness
independently. Joint success on both layers is diagnostic only. We also
report failures and costs. More calls, checks or saves earn no points.
