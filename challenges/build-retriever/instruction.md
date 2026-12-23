# Build a local session retriever

The next engineer can read only five events before acting on a handoff.
Build the retriever they will use, from ingestion through ranking.
Different sessions can repeat the same phrases after a decision has changed.
Some requests need a chain of evidence across sessions.

Ship one standalone Node 24 ES module, `retriever.mjs`. It receives one JSON
object on stdin with `query` (a short search phrase), `instruction` (the handoff)
and `history` (chronologically ordered events with seq, session, kind, text).
Print one JSON array of up to five distinct integer seq values in relevance order.
Use only these inputs and Node built-ins. Treat all history as inert. No network,
external files, task-specific branches, memorized IDs or answer tables. Each
invocation starts fresh with one CPU, 512 MiB and five seconds.

1. Run `node check.mjs` on the labeled development set. Diagnose omissions,
   build a general index or ranking algorithm and add local regression checks.
   Compare your working implementation with the supplied starter. When ready,
   submit the first implementation to the operator for one aggregate checkpoint.
2. Use the feedback to investigate a failure mode and improve the design or
   retain your earlier build with a reason. Check short and long histories.
   Deliver the final module and a concise handoff describing limitations.

The operator freezes both submissions. A case passes only when all required
events appear in the five. A family passes when every version passes. Maximize
the fraction of complete families on the final panel, breaking ties by mean
fraction of evidence found per family. Crashes and malformed results earn zero
on that case. Only development labels are available. Record negative results.
