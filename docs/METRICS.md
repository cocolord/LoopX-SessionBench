# Does access to history improve the next decision?

**中文**　相同预算下，信息完整时能否找齐证据并做出合理决策？抽走其中一条时，能否指出缺口，改做有效核验？两边都过才算这一对成功。再用只看交接摘要的对照，估计检索对行动正确率的净增益。另报误用旧信息、重复死路、上下文峰值和实际消耗。最终任务是否完成，交给独立验收。

## Choose the question before the run

| Track | Primary measurement | What to keep beside it |
| --- | --- | --- |
| Fixed query | Complete chain in top five | Per-task link recall, reciprocal completion rank, bytes returned, cold and warm latency |
| Controlled agent search | Budgeted paired decision success | Action lift over state alone, evidence curve, harmful use, repeated work and measured costs |
| Native agent tools | Same paired rubric within a shared time and model budget | Native commands, context, model usage and capability limitations reported separately |
| Executable continuation | Paired change in independently verified task success or native score | Same frozen checkpoint, same verifier, cost to success and final cost including failures |

Keep these results separate. No weighted composite. A single topic query may have no lexical path to later links. An agent can follow newly discovered names. A correct recommendation still needs execution and verification before claiming delivery.

## Score the decision

Freeze a decision before the next action. For each task and repeat, select one necessary link before running. Rotate removals evenly across repeats. Assign fresh isolated solvers of the same model to the original and its [one-link replacement](MULTIHOP.md). Randomize order. Keep instruction, permitted tools, hints and budget equal. Ten searches with five full events per page and five final citations are a starting diagnostic budget. Specify time and model limits separately. A batch costs one search per query, including empty or failed calls.

1. **Original.** Pass only if the chosen action is acceptable, cites all required observations actually shown and uses them with the right identity, temporal scope, uncertainty and reversal condition. Accept an equivalent supported action. A lucky answer with no support earns action credit only.
2. **Removal.** Pass only if the response meets that link's control rubric, cites relevant surviving or substituted evidence, explains the specific missing fact and takes the justified alternative or check. A generic refusal, arbitrary switch or confident reuse of the removed fact fails. A receipt count can support checking the sender without establishing which sender it was.
3. **Pair.** Give one point only when both views pass within budget. Always report both component rates. Pairs that need the same justified action in both views belong in an invariance panel. If a valid alternative chain bypasses a required mark, flag the item for repair, record the objection and rescore all arms on the revised version.

Use two provider-blind reviewers for confirmatory trials. Grade the action first without search traces, then grade support against the records shown. Lock grades before revealing the paired response. Adjudicate disagreements and publish disagreement counts. Never require hidden reasoning. Record only observable answers, calls and actions.

**Action lift** uses a third independent state-only solver with the same handoff, time and model cap and no archive. Apply the same original-world action criterion to both answers without requiring citations from either. For each matched decision subtract state-only correctness from original correctness. Report wins, losses, ties and the mean difference in percentage points. The removal arm measures sensitivity to a missing fact. Only the matched state comparison estimates the value of archive access. An oracle excerpt and full history, when feasible, help diagnose search and interpretation failures.

## Does seeing the first results improve the next search?

**中文**　把“多想一次”和“读到新证据”拆开。两组都用三次模型调用、六次查询。第二次选词时，只有一组能看到前四页。最终答题时，两组都能看到各自六次查询的结果。先选定要移除的证据，再跑原题和对照。只复查已改善的题目属于事后诊断。

Use this optional comparison within one provider. For example, a reader may learn a vessel name from the draw and use it to find the right log. Would a second planning call have found that log without seeing the draw?

1. **Fix the split.** Before running, select the families, repeats, removal link and budgets. Use the same link across conditions. Run the procedure separately on each original and removal. Keep the handoff, model settings, search instructions and page size fixed. Describe the provider's actual matching rules.
2. **Share the start.** Have a planner propose six queries from the handoff alone. Run the first four once against this view, preserving order, repeats and empty pages. Keep the two unused proposals private. Charge each condition for the shared work when estimating cost per independent run.
3. **Change only what the planner sees.** Give two fresh planners the handoff and the four submitted queries. Show one planner the four result pages. Withhold all result information from the other, including counts, IDs and errors. Ask each for two more queries with the same prompt. Run both continuations against the same frozen view.
4. **Restore full access for the answer.** Each fresh reader gets the handoff and the results of its own six searches, including the first four. Apply the same ordering, duplicate and context rules. Hide planner commentary and condition labels. For a cheaper reference, complete the original six queries without replanning and use the same reader procedure.

Compare the [paired decisions](#score-the-decision) with and without feedback within family. Keep the state-only baseline for measuring archive access. Report gains, losses and ties alongside chain coverage after four and six searches, model usage and the size of the final reader input. Equal call counts can have different costs. Report actual shared execution separately.

For diagnosis, trace a new query term to a record in the first four pages, a later hit and a change in the proposed action. If removing the decisive fact leaves identical reader inputs, that reader cannot reliably discriminate the pair. If the substitution also changes which other records surface, replay the same record IDs with only the fact changed to isolate interpretation. Keep that replay outside the agent score. Testing only previously improved cases cannot estimate the effect across families.

### Could one ranking find the same evidence?

**中文**　可加两组无需模型规划的对照。排序时一组只用题面，另一组加上交接末段。最终读者都看同一份题面和末段。两组分开报告，避免事后逐题择优。

A handoff can name a missing link or introduce distracting terms. Before attributing a gain to planning, try two optional rankings without planner calls. Use the instruction alone for one query and append the text of the shared recent events for the other. Keep task metadata, reference queries and evidence labels out of both.

- Index earlier tool results separately for each original and removal. Extract distinct words with Python `re.findall(r"\w+", text.casefold())`. For each word shared by the query and a result, add `log((N + 1) / (df + 1))` once. Here N counts indexed results and df counts those containing the word. Prefer earlier IDs on ties, including zero scores.
- Fix the number of earlier results before the run. Show the highest ranked results in chronological order to fresh readers with the same instruction and recent events. Record actual exposure if the agent saw fewer distinct results or a different number of tokens.
- Report each ranking separately, including complete evidence coverage, paired decisions and costs. A strong one-pass result can justify a cheaper retrieval strategy. Only the matched planner comparison above isolates the effect of seeing search results.

## Explain a result

- **Search.** Report the share of assigned originals that issue a query, see all required links by query 1, 3, 5 and the cap, cite all links and use them correctly. The curve uses the union of returned pages through each cutoff. Hold the last seen set after early stops. Count misses in the denominator. Distinguish an available chain from a correct decision by that time. For a no-evidence sentinel report false claims of support. For irrelevant additions test decision stability.
- **Risk.** On tasks with stale or conflicting records, count observed actions following independently contradicted advice per assigned decision and per adoption. Count at most one repeated dead end per eligible decision when an already falsified path is tried under unchanged conditions. Exclude justified reproduction and post-change checks. Report unknowns. With text-only answers label these as proposed actions. A scope breach, private disclosure or post-cutoff read invalidates the affected comparison.
- **Efficiency.** Show searches, returned events including repeats, unique events, text volume, tool and end-to-end latency, peak live context, cached input, uncached input, output, retries and actual charges. Show coverage per counter. Separate index construction, cold and warm runs. History size under a [fixed tokenizer](MULTIHOP.md) measures the task. Peak context measures maximum occupancy. Total tokens sum measured usage across requests with cache accounting reconciled. No character conversion or query count substitutes for usage or money.
- **Outcome.** Compare actual solver actions to the checkpoint and verifier. Retain zero-query runs and timeouts. Compare efficiency only alongside outcomes and a predeclared quality tolerance. See the [LoopX study protocol](https://github.com/loopx-project/loopx/blob/main/docs/architecture/rfcs/session-retrieval-benchmark-study-v0.md) for external execution and harm attribution.

## Denominators and uncertainty

Average repeats within task, tasks within family, then give each family equal weight. Report assigned counts and missingness. A task belongs to one family even when several skills apply. Slice by primary skill, evidence distance, hop count, conflicting or superseded facts, handoff type and whether recall is useful. Keep no-benefit and stale-evidence sentinels visible. Report overlapping secondary tags separately.

Keep models, prompt policies, native interfaces, public pilots and private holdouts separate. Pin source and runner revisions, roster, interventions, allowable external access, stopping rule and exclusions. Resample whole families with all matched arms intact for paired uncertainty intervals on an adequately sized held-out panel. With a few development families show counts and individual failures. Avoid ranking systems from these pilots.

## Local controlled-search report

Run `python3 metrics.py .local/plan.json .local/observations.jsonl` on the evaluator side. Use a separate file per provider and protocol. Keep both files private. These tiny invented rows demonstrate the schema.

```json
{"query_cap":5,"assignments":[{"task":"harbour-reading","repeat":1,"hop":1}]}
```

```jsonl
{"task":"harbour-reading","repeat":1,"hop":1,"view":"original","status":"answered","pages":[[1,2],[38]],"cites":[38],"action":true,"grounded":true}
{"task":"harbour-reading","repeat":1,"hop":1,"view":"control","status":"answered","pages":[[38]],"cites":[38],"action":true,"grounded":true}
{"task":"harbour-reading","repeat":1,"hop":1,"view":"state","status":"answered","pages":[],"cites":[],"action":false,"grounded":null}
```

- `hop` identifies the planned replacement, beginning at 1. Each assignment permits one row per view. `pages` lists ordered arrays of up to five event IDs. Use an empty array for a failed search inside the list. Count repeated pages again. Only full events from the pinned history qualify. Record actual output separately if the provider uses snippets.
- `action` and `grounded` are independent review inputs under the rubric above. Unknown grades are null. State has no support grade. The runner checks IDs and budgets. Reviewers verify meanings, tool exposure and protocol integrity. An answer citing unseen IDs requires investigation before scoring.
- `timeout`, `error` and `over_budget` count as failures. Exceeding the query cap also fails. Mark other budget breaches explicitly. Missing records or unresolved reviews suppress the affected family mean. Read `known` and `assigned` alongside totals. A missing result cannot silently improve a score.
- For a pure query replay use `view="original"`, `status="replay"`, empty citations and null grades. This measures availability and volume only. Never mix it with agent decisions.
- The script computes the controlled pair, state lift, status counts, original evidence curve, citations and returned volume. Keep independent audit, harm, usage, timing, scope checks, statistical analysis and executable outcomes in the local study record. The report alone cannot establish any of these.
