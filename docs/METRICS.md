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
- `original_searched` counts original runs with at least one query. Its family mean gives the family-balanced share. Empty results and failed searches count as attempts. For replay this describes the supplied calls only. `original_unique_events` counts distinct event IDs within each run. Subtract its total from `original_events_shown.total` to count repeat exposures. Both volume counters include over-budget pages, even though the evidence curve stops at the cap.
- `original_single_page_chain_by_query` asks whether **any one** result page seen by each cutoff contained every required record. Compare it with `original_chain_by_query`, which combines pages. If pages return A, then B, then both, the union succeeds at query two and a single page succeeds at query three. A later query may depend on clues from earlier pages. Neither curve proves a minimum search count or a correct decision. Document which recent records the reader also received outside search.
- `original_prefix_chain` and `original_suffix_chain` check whether reading just the first or last *n* events would expose every required record. For each original run, *n* counts distinct event IDs returned through the query cap. Repeats, empty pages and later queries add nothing. With six events and required IDs 2 and 4, four distinct results buy a prefix that covers both. The last four omit ID 2. Compare each baseline with `original_chain_by_query` at the cap. These are search-only comparisons. They exclude separately supplied context and match event counts only. They cannot establish equal token costs, correct decisions or admission.
- `paired_same_returns` counts pairs where search returned the same set of (event ID, exact text) within the query cap. A replacement at the same ID changes the set. Order, repeated hits and page boundaries do not matter. Two empty sets match, so check statuses for failed runs. Missing sides and replay-only observations are unknown. This diagnoses whether search exposed a difference. Recent context, queries and presentation may still differ. It does not change decision scores.
- The script computes the controlled pair, state lift, status counts, original evidence curve, citations and returned volume. Keep independent audit, harm, usage, timing, scope checks, statistical analysis and executable outcomes in the local study record. The report alone cannot establish any of these.

## Could a reader ignore the question?

Use `python3 metrics.py plan.json observations.jsonl --tail-events 20` if every reader already saw the final 20 complete events. Use zero for search alone. Omit the option to leave the report unchanged. If readers received different context, split the runs by protocol first.

The optional `shortcuts` section covers original runs only. All readers have the same recent events, up to the entire history. `extra_events` counts distinct IDs returned through the cap outside that shared tail. For example, if the last two events are 9 and 10 and search returns 2, 9 and 2 across two calls, each reader gets one additional record.

- `tail_only` checks whether the shared context already contains every required record. `search` adds the actual returned events.
- `prefix` and `recent` spend the additional allowance starting at the beginning or just before the shared tail.
- `shortest_chars`, `longest_chars`, `shortest_words` and `longest_words` select up to that many earlier tool results by Unicode character count or whitespace-separated word count. Earlier IDs win ties in both directions.
- `most_digits` and `most_uppercase` rank the same tool results by descending counts of Unicode digits (`str.isdigit`) or uppercase characters (`str.isupper`), breaking ties by earlier ID. These checks can expose distinctive formatting even among equal-length records. Neither selector reads the question or evidence labels.

Each coverage measure asks whether all required records are available. A failed search can still have complete evidence in the shared context. These diagnostics never give credit for an action or citation. If a length rule finds the chain, try a fresh reader with just those records and the same tail. Check the text budget too. Long records may cost substantially more to read.
