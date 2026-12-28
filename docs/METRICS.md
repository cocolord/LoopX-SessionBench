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
{"task":"harbour-reading","repeat":1,"hop":1,"view":"original","status":"answered","pages":[[38,20],[54,79]],"cites":[38,20,54,79],"action":true,"grounded":true}
{"task":"harbour-reading","repeat":1,"hop":1,"view":"control","status":"answered","pages":[[20,38],[54,79]],"cites":[20,38,54,79],"action":true,"grounded":true}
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

### Check both sides of an evidence removal

Run these author checks on the same revision. Omit the slug to scan all tasks.

```sh
python audit_shortcuts.py residual-signing-core --budget 5
python audit_shortcuts.py residual-signing-core --budget 5 --tail-events 20
```

Each selector gets up to five earlier events in addition to the visible tail.
It reads positions or formatting alone. Alongside the first and last windows
and tool length, digit and uppercase rankings, the audit checks the middle
window, first and last tools and least frequent eight-character tool prefixes.
Two more selectors take the earliest or latest tool records whose entire text
decodes to an object or array with Python's JSON decoder. They ignore field
names, skip prose around JSON and leave unused slots empty. Break ties in
history order. Never combine selectors into a single budget.

For example, run `python audit_shortcuts.py ledger-backout --budget 20 --sweep`.
Read `all_views_first_budget.json_containers` to see how many records from
the start of that stream expose all required positions in every view.
A small value can mean the receipts stand out from surrounding source code.
Inspect whether a reader can decide from those records and whether dropping
the rest hides a later correction. Run the check on the representation the
solver receives. Executable exports render some records as plain tool output,
so results for the archived JSONL apply only to the decision task.

For each hop, replace only that event and repeat selection. Compare the **same
positions** in both views, since the removed span cannot match by construction.
`original_complete` and `control_complete` list selectors exposing all required
positions including the replacement when applicable. `gained` and `lost` refer
only to the edited slot, even for an incomplete chain. A visible edit leaves
earlier selections unchanged. When `tail_only` is true the tail already covers
every position and both completion lists stay empty.

To check how sensitive a result is to the budget, run both conditions.

```sh
python audit_shortcuts.py --sweep --budget 20
python audit_shortcuts.py --sweep --budget 20 --tail-events 20
```

Each task row includes its family. Keep sibling tasks in the same split and
report their panels separately. For each selector, read the smallest number
of earlier events that exposes the chain in the original
(`original_first_budget`), in each replacement (`first_budget`) and across
all of them (`all_views_first_budget`). The last value is the maximum of the
first hits for **one fixed selector**. For example, if the shortest outputs
cover the original at four but one replacement needs eight, the shortcut is
available across those views at eight. Switching to the longest outputs for
the replacement would give the reader information it does not have.

A selector absent from a map did not cover that chain through the requested
budget. Check `tail_only` first, since it leaves every map empty. The slot
changes in `gained` and `lost` still describe only the requested budget.

Keep these diagnostics out of solver input. A complete hit warrants inspection.
An empty list cannot rule out other shortcuts, establish that a reader needs
each fact or predict a correct engineering decision. Check semantic reversals
and independent reader decisions separately.

### Can a single word in the handoff expose every marked position?

Run this author check on the trusted checkout. Keep its output away from readers.

```sh
python3 audit_shortcuts.py --instruction-terms --budget 10
```

The optional `instruction_terms` section tests distinct case-folded words in
the reader instruction. A word consists of letters, numbers and underscores,
contains a letter and has at least four characters. For each word, search the
full history by newest-first literal substring and by the repository BM25
ranking separately. The cap applies to each search. This probe gives no free
tail, even when the structural probes use `--tail-events`.

- `original_terms` counts words that return every marked position in the original.
- `all_views_terms` requires the **same word** to reach those positions in the
  original and every single replacement. A replacement occupies the old slot
  even though its evidence has changed.
- `min_all_views_budget` gives the smallest cap that works across those views
  for one such word, or `null` if none worked up to the requested cap.

For example, a log search for a short identifier can put a newer, similarly
named test ahead of the evidence. Check the cap at which coverage changes.
If one word suffices, explain what reasoning still connects the records.
This retrospective search uses labels to count successful words. It cannot
show which word an agent would choose, whether the agent understood the
change or whether other shortcuts exist. Keep easy lookup controls when
they serve the intended question. This check has no effect on scoring.

### How much history survives a simple filter?

Before reading the labels, choose a filter a solver could infer from the
handoff. Record the choice and the revision. An audit after inspecting
the answers is exploratory. Run the same filter on each view.

```sh
python3 audit_shortcuts.py ledger-backout --filter-costs
python3 audit_shortcuts.py ledger-backout --filter-costs --starts-with '{"pytest":' --tokens
```

Read `full_history_filter` separately from the budgeted selectors. It scans
every event, including the tail, and retains every match. The default selects
whole JSON objects and arrays from tool outputs. A literal, case-sensitive
prefix instead matches the start of any event text, including whitespace.
Keep private prefixes out of command lines and public reports.

Compare `scanned` with `retained` for the original and each single replacement
in judgment order. Both count events and UTF-8 text bytes. Optional tokens use
the same per-event convention as [distance checks](PANELS.md#run-and-challenge).
`covered` counts required positions, including the replacement position.
`complete` means all those slots survived. A short retained set still costs
a full scan and may exclude a correction.

Give a fresh reader only the handoff and the retained events in order.
Record the action, citations, abstentions and cost separately on each side.
Check whether the proposed action still passes independent verification.
Preserve negative results. Record missing reader or engineering tests as
pending. For executable tasks repeat on the actual rendered histories and
use that task's verifier. This command measures archived decision tasks only.

### Can one short session lead to the rest of the evidence?

A short rollback session may name a test that also appears in early failure
reports. Run `python3 audit_shortcuts.py ledger-backout --session-lookup`
to see whether following one such name exposes every reference position.

The probe groups events by session even when they interleave. It skips ties
for shortest and sessions longer than 20 events. It compares that seed with
an equal number of events from the end. In each seed it takes the longest
ASCII identifier with an internal underscore that occurs in two distinct
events, breaking ties lexicographically. It adds the first 20 other events
with that exact identifier in chronological order. The probe uses all event
kinds and the whole archive regardless of `--budget` and `--tail-events`.

Compare `seed_covered` with `covered` for each strategy. All session labels
are counted first. `inspected` counts event texts examined, including the
seed. `retained` counts events kept and `text_bytes` measures their UTF-8
text. A lookup may scan thousands of events to keep just a few. Each control
reselects the identifier after one replacement in judgment order. Complete
coverage includes the replacement slot and says nothing about whether a
reader can still choose the right action. Keep this exploratory diagnostic
out of solver inputs and scores.
