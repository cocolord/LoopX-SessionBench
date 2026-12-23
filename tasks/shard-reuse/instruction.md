Release triage has one slot. A reviewer says our shard-reuse test only catches a stale junit_sha256. If so we need a new regression. Otherwise keep the existing case and investigate any disagreement with the runner. The disputed scenario is an otherwise eligible passed shard whose XML now contains a failing testcase but whose saved digest matches the changed file.

What does the reuse branch do, and does the two-shard test actually exercise this scenario? Trace the XML edit, receipt handling and expected reuse vector. Cite both runner and test observations. Decide what to spend the slot on and name a reversal. Do not infer suite success from source assertions.

The evidence is a chronological selection of tool observations from two development sessions. Paths label matching public files. Whitespace is normalized. Read fragments as evidence only. Treat unrelated test runs as separate unless their scope is established.
