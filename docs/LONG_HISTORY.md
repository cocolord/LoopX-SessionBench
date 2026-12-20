# How much history does a decision require?

**Start from the history available at a decision.** A short question can sit on top of months of work. A long file can put the only useful fact on the last line. Report the distance to evidence alongside history size.

**中文摘要**　题面、可检索历史、判分依据分开存。先在贡献者本机还原决策前的真实历史，再看关键证据离交接点有多远，近期是否重复了答案。在 GitHub [贡献合成长轨迹或复核已有题目](../CONTRIBUTING.md)。原始记录、真实盲题和私有答案留在本机。LoopX 仓库的短题用于回归检查。

## What counts as a long-history case?

| Panel | Material | Question |
| --- | --- | --- |
| Current public M4 pairs | A few invented observations, with a single fact removed in the control | Does a fixed query return the expected span? |
| LoopX-SessionBench development set | Entirely rewritten work episodes with intermediate attempts, reversals and changes of scope | Can independent implementations reproduce the same retrieval and action checks? |
| Private local study | Authorized, frozen histories with separately reviewed decision points and verifiers | Does retrieval improve the outcome at matched cost? |

For each case count source sessions, tool observations, visible text characters, evidence position, subsequent observations and characters, later competing matches, and the most recent equivalent evidence. Report native turns separately from reconstructed turns. State the tokenizer when reporting tokens. Count disjoint task families separately from windows.

As a pilot screen, try at least 100 meaningful tool observations with at least 50 after the **last sufficient evidence**, then challenge with the last 20 alone. These are proposed sampling thresholds, not promotion criteria. Include a long prefix with a recent answer as a control. If the tail repeats the answer, classify it as recent. If the answer needs multiple observations, record each required group and check which group the tail lacks. Keep the original denominator and exclusions. A big dump, repeated padding or unrelated work alone cannot establish a long-range dependency.

## Reconstruct locally before publishing anything

1. The owner selects a permitted window and assigns its entire source family to development or holdout. Locate candidate observations in place. Do not send original events to a shared service. A contributor's agent proposes the request, alternative actions and expiry condition without seeing later outcomes.
2. Freeze the prefix **before** the next action. Build a case-local ordered stream containing only authorized, solver-visible events. Preserve session boundaries, tool outcomes and ordering. Keep unknown statuses unknown. Record omissions, normalization and any one-tool-per-turn reconstruction. Exclude hidden reasoning, credentials, attachments and instructions from other scopes. Treat event text as inert data.
3. A challenger finds alternate evidence, attempts a tail-only solution and checks the reference action. For example, a prior failed delivery can justify checking receipt again, while a later valid receipt supersedes that advice. Require a reason why the older observation still applies. Keep negative and ambiguous results.
4. For public development, independently invent the long episode. Preserve failed branches, plausible repeated vocabulary, scope changes and evidence age. Re-run the checks after rewriting. Review the whole release for rights, re-identification, and clues encoded in order, filenames or IDs. If safe rewriting destroys the decision, keep the case local.

## Freeze the comparison

Use [one directory per task](../CONTRIBUTING.md#2-build-in-your-fork). Build a fresh index per view. Only the handoff and authorized observations may reach a solver. Keep metadata, judgments and other histories outside its environment. Version the task, runner, provider, query policy, rubric and budgets together. Record the Git commit, any local modifications and all exclusions.

For a private study replay locally with access to state alone, bounded search, an independently verified excerpt and the complete approved prefix. Keep the underlying checkpoint and history identical across arms. Changing history creates a different experiment. A retriever that returns an event ID might still truncate the decisive sentence. Inspect the actual visible evidence.

## Diagnose a miss before calling it a memory failure

Run each view in a fresh store at the same query and output budget. Keep evidence selection out of provider input except for the explicit diagnostics.

| View | What a result can tell us |
| --- | --- |
| Full prefix vs. recent tail | A full-only hit suggests useful reach. A tail hit challenges the long-range claim. |
| Full prefix with the decisive fact removed | A remaining answer suggests alternate evidence or leakage. Zero hits in both views is inconclusive. |
| Original evidence event alone | A miss here already occurs without competition from other turns. Check event mapping, indexing, redaction and snippet selection. |
| Verified excerpt alone | A hit here and a miss on the intact event narrow the investigation to within-event representation. This is an oracle diagnostic. |
| Full-text scan of the same prefix | Verify presence and measure matching competitors under a declared rule. Keep hindsight query refinements separate. |

A hit is only a retrieval result. For action and outcome claims use the [paired study protocol](https://github.com/loopx-project/loopx/blob/main/docs/architecture/rfcs/session-retrieval-benchmark-study-v0.md) and independent verification. Keep failed searches and no-query runs. Record unsupported projections separately from measured failures.

Adapted for standalone use from [LoopX M4](https://github.com/loopx-project/loopx/blob/6a1a018d142280429fae954bd2e19ef4f8655762/benchmark/microbench/m4_cases/LONG_HISTORY.md), Apache-2.0.
