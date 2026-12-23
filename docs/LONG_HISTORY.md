# How much history does a decision require?

**Start from the history available at a decision.** A short question can sit on top of months of work. A long file can put the only useful fact on the last line. Report the distance to evidence alongside history size.

**中文摘要**　题面、可检索历史、判分依据分开存。先在贡献者本机还原决策前的真实历史，再看关键证据离交接点有多远，近期是否重复了答案。在 GitHub [贡献合成长轨迹或复核已有题目](../CONTRIBUTING.md)。经授权脱敏的真实历史可按 [Native](PANELS.md) 提交。原始记录、真实盲题和私有答案留在本机。LoopX 仓库的短题用于回归检查。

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
4. For reconstructed Core and Long tasks, independently invent the long episode. Preserve failed branches, plausible repeated vocabulary, scope changes and evidence age. Re-run the checks after rewriting. Review the whole release for rights, re-identification, and clues encoded in order, filenames or IDs. If safe rewriting destroys the decision, keep the case local.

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

## Label the decision

在 `task.json` 的 `dimensions` 数组中，第一项是主能力，其余是辅助能力。每项写一条可以被反例推翻的验收标准。按题计分，多标签只用于切片。题目长度、证据位置和难度各自报告。

Use one primary skill for the mistake that changes the next action. Add a supporting skill only if a reader can fail it independently. For example, a reader may locate a receipt yet apply it to the wrong run. Give each `id` a `criterion` that specifies observable behavior consistent with the judgment. Keep labels out of the solver packet.

| ID | What does the reader need to establish? |
| --- | --- |
| scope-binding | Which run, job or version does this observation govern? |
| provenance | Where did the effective input or receipt come from? |
| supersession | Which authorized change is in force at cutoff? |
| causal-diagnosis | Which stage failed given the observations? |
| experiment-validity | Did the comparison actually vary the intended input? |
| retry-policy | What can advance without repeating exhausted work? |

`python3 bench.py coverage` counts each task once under its primary skill and once under each applicable skill in `any_role`. Only primary counts sum to the task count. Track distinct families too. Variants stay in one split. Propose new skills with an example that existing criteria cannot express.

## Compare retrievers

Run `python3 bench.py check` for lengths in Unicode code points of event text alone. `chars_after` and `tools_after` exclude the marked event. `windows` reports whether the mark falls inside the last 20, 100, 500 or 1,000 events. `later_matches` counts literal competitors after it. These are **position diagnostics**. Read the suffix for equivalent evidence and try the next action before calling a dependency long. With a recent answer, keep it as a recency control. Report native and synthetic sizes separately where disclosure permits.

Check for position shortcuts across tasks. In `check`, `earlier_matches` and `later_matches` count other events containing the literal query on either side of the evidence. Add one to each to get its position from the oldest and newest ends respectively. The latter is `rank`. If positions repeat, try selecting by position alone, then add a neutral query mention before or after the evidence in a scratch copy. Verify that the right action stays the same. Report any rule chosen after seeing the answers as exploratory. A shared position alone does not invalidate a task.

Try selecting evidence by length alone. In `check`, `tool_length_ranks` lists one position per marked event in judgment order. Sort tool results by text length in Unicode code points, shortest first, breaking ties by ascending sequence ID. Positions run from 1 through `tools`. A mark on any other event kind gives `null`. For example, if four short records and one long record stand out, test whether selecting the four shortest and the longest recovers the evidence. Inspect tied lengths before attributing a hit to length. Compare the detail of routine and decisive records and their replacements. Avoid padding.

Use `longest_tool_ranks` to check the opposite end in both views. Each entry gives the marked tool result’s one-based rank by descending Unicode code points (`chars`) and whitespace-separated words (`words`, Python `str.split()`). The corresponding `control_chars` and `control_words` rank its replacement against the same unchanged peers. Non-tool marks give `null`. Earlier sequence IDs still win ties, so reversing a shortest-first list can give the wrong answer. A rank at most five exposes that observation to a longest-five reader. Try answering with just the handoff and those five texts in chronological order before concluding that the shortcut solves the task. These ranks do not affect scoring or admission.

Run `python3 bench.py compare [SLUG]` on the original history. A missing rank means a miss within five. Hit@5 counts tasks with the marked event and span. MRR@5 averages reciprocal ranks over all tasks including zero for misses. Each task has equal weight even when skills overlap. Report the task set and revision. No rankings use the label, span, family or judgment. The author supplies a literal query known to occur in the target. This favorable assumption tests ranking with a known clue.

| Method | Input and policy |
| --- | --- |
| recent | Last five events, newest first, no query |
| literal | Case-insensitive substring matches for the fixed query, newest first |
| bm25 | Fixed query over event text |
| bm25_instruction | Separate trial with the whole handoff, no supplied clue |
| obelisk_0.5.0 | Optional CLI search with the fixed query and native ranking |

BM25 treats one event as a document. Use casefolded Unicode word runs, distinct query terms, no stop list, positive IDF `log(1+(N-df+0.5)/(df+0.5))`, k1=1.2, b=0.75, positive scores only and newest first on ties. This simple tokenizer has limited support for unsegmented text.

### Optional Obelisk run

Use a trusted [Obelisk CLI](https://github.com/tommy0103/obelisk) with Node 22.13+ on PATH. The optional install needs network access. The runner uses only local processes. No service, agent, existing transcripts or direct database access are needed.

```bash
prefix=$(mktemp -d)
npm install --prefix "$prefix" --ignore-scripts --no-audit --no-fund @obelisk-apps/cli@0.5.0
python3 bench.py compare --obelisk "$prefix/node_modules/.bin/obelisk"
```

For each task the adapter uses fresh temporary home, Codex and Obelisk directories. It projects synthetic text as one Codex user message per event, preserving session boundaries and order with invented timestamps. Roles and tool structure are flattened. It checks session identities and counts, then maps each returned message to its exact text and sequence. Version, indexing or mapping errors abort the comparison. Search requests five hits with zero context. This measures that particular full-text interface. Agent-guided search, action quality and cost require separate trials.

Adapted for standalone use from [LoopX M4](https://github.com/loopx-project/loopx/blob/6a1a018d142280429fae954bd2e19ef4f8655762/benchmark/microbench/m4_cases/LONG_HISTORY.md), Apache-2.0.
