# Multi-hop evidence and agent retrieval

**中文**　把问题拆成缺一不可的证据。第一条用于启动检索，其余证据可以使用沿途发现的新名称。逐条替换，验证缺失后需要改判或追问。固定查询、Agent 自选查询和自由使用原生工具分开报告。命中整条链、决策正确和真实任务完成是三项不同的结果。

## Author a chain

Keep the four task files and existing first mark in `judgment.json`. The first mark is the entry point for a topic query. For two to five required observations add a `links` array there. Each additional object has exactly `seq`, `span`, `control_text` and `control_accept`. A single observation can contain multiple facts. Use distinct records. A later link need not mention the original query. Keep literal membership unchanged in each replacement. Describe the changed check in each control. If two records are interchangeable, requiring both makes a valid solution fail. Report that ambiguity instead of adding a link.

- Compare `evidence_session_positions` across families to spot repeated placement. Number sessions from one by first appearance in the full history. A resumed session keeps its number. Positions follow the same order as `gaps` (primary, then links). For example, `[2, 2, 3]` places three marks in two sessions. Verify that the reader actually needs both sessions before claiming a cross-session dependency.
- Run `python3 bench.py check SLUG`. `rank`, `gap`, `windows` and `pilot_size` describe the entry point. `gaps` follows judgment order, and `chain_windows` tests whether a suffix contains all marks. `chain_tools_after` counts tool results strictly after the latest marked event in history order. `chain_pilot_size` applies the [suggested screen](LONG_HISTORY.md) of 100 tool results overall and 50 after that event, even for a single mark. Verify that those observations are meaningful and check for later equivalent evidence. Look for semantic duplicates, position-only shortcuts, recognizable formatting and unrelated bulk.
- Run `python3 bench.py challenge SLUG .local/view-2 --hop 2` for the first additional link. Numbering begins at 1 for the original mark. Use a fresh path and fresh readers for each ablation. Keep the key and unassigned view out of reach. A mechanical removal miss is necessary but insufficient. A reader might still justify the same action.
- `score` requires all spans within the final five cited event IDs. `compare` reports the number of distinct links recovered by each method and the rank at which the chain is complete. Reciprocal rank uses that completion rank, zero for incomplete chains. Existing one-mark scores are unchanged. Do not average partial credit into complete-chain hit rate.

For a **128 Ki token** claim, report the tokenizer, history size, and text following the earliest required observation. Require at least 131,072 intervening tokens for that distance claim. Also report the distance after the last necessary observation. A long suffix provides no assurance that all of it matters. For optional local measurement install tiktoken 0.12.0 and cache o200k_base separately. Count each event independently, excluding JSON, metadata, separators and the question.

```python
import bench
import tiktoken

encode = tiktoken.get_encoding("o200k_base").encode_ordinary
for folder in sorted(bench.TASKS.iterdir()):
    _, _, events, gold = bench.load(folder.name)
    sizes = [len(encode(event["text"])) for event in events]
    print(folder.name, sum(sizes), [sum(sizes[e["seq"]:]) for e in bench.evidence(gold)])
```

## When two changes interact

**中文**　先分别替换两条证据，再把两处改动放进同一段历史。检查组合是否自洽，写下此时应该采取的行动。再试着删掉整条记录。一个字段不再影响决策时，同一行的其他字段可能仍然必需。

Choose two plausible changes that affect the same decision. Check the
handoff and surrounding records for contradictions. Predict the action
with both changes in force, then test whether the reader still needs
each record. These are local author checks on the same family. Keep the
original judgments and report the checks separately from scored trials.

- In [queue-bypass](../tasks/queue-bypass/), switch event 24 to FIFO
  and event 33 to checksums. Moss still blocks Rush. Even removing 33
  leaves the next check clear. Restore the original skip policy and
  the missing clearance now matters.
- In [shared-completion](../tasks/shared-completion/), attribute the
  completion at the start (15) and cancel the swap (23). Each edit
  alone changes the release to production. Together they still select
  production. The swap no longer matters, but removing 23 also erases
  the starting slots. Reverse those slots to see the release change.

Run both examples from the repository root.

```bash
python3 -m unittest -v \
  test_incident_cores.IncidentCores.test_queue_order_can_make_clearance_irrelevant \
  test_incident_cores.IncidentCores.test_start_attribution_still_needs_the_route
```

## When to pause a decision

**中文**　找齐引用后，再问一次，别处有没有同样有效却指向相反结论的记录？用同一份交接说明，分别测试可执行、需补证和需核对冲突的情形。追问要说明具体缺口和下一步。单说“不确定”不算通过。

Try this local author check on [callback-order](../tasks/callback-order/).
The incident team needs the upstream for Monday production. The assignment,
live policy and final issue order select birch B9. The last arrival can mislead.

```bash
python3 -m unittest -v test_incident_cores.IncidentCores.test_complete_citations_can_hide_a_conflicting_reply
```

Each row starts from the published history. The test changes one field in memory.

| View | What a grounded answer would do |
| --- | --- |
| Original | Report blue from event 29. The contrary final receipt at 27 is for Sunday. |
| Change 27 from Sunday to Monday | Hold the update. Now 27 says gold and 29 says blue for the same Monday birch B9. Reconcile both exports against the signed payload for that issue. |
| Make the day at 29 unreadable | Request a legible Monday birch B9 receipt. The local replay at 30 cannot establish the result. |
| Replace 29 with its valid control | Report gold for Monday birch B9. There is one applicable final reply again. |

Events 4, 14, 23 and 29 pass the original citation check in **both** the
first and second views. Reading only those events yields blue in both.
A reader checking the full history can see why publication must wait in
the second view. Switching production to cedar makes the birch conflict
irrelevant. A blanket refusal would fail this check too.

### Check the scope of a competing record in Long

**中文**　在同一会话中放入一条足以改变决策的记录，再只改它的适用范围。原来的五条引用在两种情况下都能得分。只有同一波次或同一个构建的有效记录互相矛盾时，才需要暂停并核对。

```bash
python3 -m unittest -v test_panel_pairs.PairedDecisions.test_complete_citations_can_hide_a_long_conflict
```

The test replaces an unmarked tool result in memory. In both examples the
five original citations still pass. Try reading the remaining history too.

| Task | Conflicting record | Change only its scope |
| --- | --- | --- |
| [Signing](../tasks/residual-signing-long/) | At 1674 the controller signs F9 for orbit-73 while 1673 says K2. Check the controller's frozen pin before dispatching or reconciling job-581. | F9 applies to orbit-79. Reconcile job-581 under K2. |
| [Rollout](../tasks/retrieval-rollout-long/) | At 2048 the sealed peak53 journal reaches 65 passes at 210 kTok. Event 2047 puts it at 211, beyond the cap. Confirm the meter before promoting a build. | The new journal belongs to spruce142. Promote vale81 by one pass. |

With the original record withheld, the rival alone flips each decision.
With both present, changing their order cannot settle the conflict. These
are fixture checks. They do not measure whether an agent will notice the
conflict or ask the right question.

### When do similar reports matter?

**中文**　连续五词的重复率可以提示评审检查模板。先问重复记录各自在证明什么，再试着用一条相似记录替换另一条。即使五条引用仍能得分，测试顺序可能已经缺了一种，或同一个交付对象出现了两份冲突凭据。

In these public Long cases, change one **uncited** event in memory. The
five marked records stay identical and pass the citation check in both
views. A reader restricted to those five cannot distinguish the two.

| Case | Original check | Edit and required follow-up |
| --- | --- | --- |
| [fixture-boundary](../tasks/fixture-boundary/) | Cedar detects stale dispatch in all 120 distinct orders. | Replace 1345 with another copy of 1366. The two reports have the same set of words. All 120 reports still show detection, but only 119 orders remain. Keep the reservation and request the missing order before shipping. |
| [caption-cache](../tasks/caption-cache/) | Only a sealed carton can assign the box for K751. A later return has no authority. | Make the return at 1362 a seal. Two eligible maps now assign different boxes. Hold dispatch and reconcile the seals. |
| [route-inheritance](../tasks/route-inheritance/) | The delayed ledger at 1296 applies to an earlier cut. | Change its signed cut to 11. Two ledgers now name different customer runs. Recover the signed assignment before diagnosing the worker. |

```bash
python3 -m unittest -v test_repeated_records
```

These tests check one necessary condition per decision. They do not score a
reader or establish that every event is necessary. When proposing a shorter
history, rerun the checks on the original and the edited view. Report what
can still be verified, including missing orders and competing records.

### Run an independent diagnostic

For a similar diagnostic, freeze the views, budget and expected actions before
the trial. Give each fresh reader one view and the same handoff. Keep these
hints out of the solver room. A search miss alone cannot establish absence.
Require a visible gap or a justified coverage check. For a conflict, require
both incompatible records in the same scope. Ask which check would resolve it.

Report supported decisions over all answerable assignments. Over all assignments
requiring recovery, report justified requests and unsupported definitive answers
separately. Keep timeouts and generic stops in the denominators and show their
counts. Withhold rates for empty groups or missing independent judgments.
If the explanation needs more than five events, document the extra support
in the separate review and keep the five-ID citation limit intact. Native
tool calls follow their own budget. This exercise adds no scored views and
does not change the [published metrics](METRICS.md).

## Fixed-query provider runs

Use Node 24.21, a trusted [LoopX checkout](https://github.com/loopx-project/loopx/tree/9d669e43daea29bd19111bfa5b3b0f0733e163bf) at the tested revision and the optional [Obelisk 0.5.0 installation](LONG_HISTORY.md#optional-obelisk-run). Both provider flags are optional.

```bash
SESSIONBENCH_LOOPX="$checkout" python3 -m unittest -v
python3 bench.py compare --loopx "$checkout" --obelisk "$prefix/node_modules/.bin/obelisk"
```

The LoopX adapter loads the Workbench Store, WorkbenchSessionRetrievalProvider and WorkerSessionRetrieval in a temporary workspace. It binds each session as a synthetic prior handover with a cutoff, uses locate then search and verifies indexed input text against every event. LoopX represents each event as a user turn just as the Obelisk adapter projects it as a user message. LoopX limits indexed input to 400 characters and applies redaction. Changed text or incomplete indexing aborts the comparison. A full page explicitly marked budget-truncated is usable. Production lineage remains unverified. This tests the provider and engine directly, excluding daemon transport, native role fidelity and real workspace access. Never point an agent at a personal index.

In the temporary LoopX store, start and end events use consecutive synthetic milliseconds in global history order. The adapter checks the indexed end time for every turn. This prevents import speed from changing cross-session score ties. The timestamps carry order only. Do not interpret them as elapsed task time. Record the adapter revision when comparing runs with earlier imports.

### Check what sess can index and read

**中文**　检索前先核对索引与全文读取。即使已知引用能读出全文，正文尾部的关键词也可能搜不到。投影不一致的题单列，保留在尝试总数中。

From the repository root, run this operator check with Node 24 and a trusted, pinned LoopX checkout. Supply only approved synthetic history. Keep the output outside the solver room.

```bash
node --experimental-transform-types loopx_session.mjs "$SESSIONBENCH_LOOPX" --audit-projection \
  < tasks/caption-cache/history.jsonl
```

The check imports the same history as search. It compares every indexed turn and reads the provider's own paginated `read_slice` response from a **known** session and event reference. It emits counts only. `exact_index` counts unchanged inputs. `prefix_only` counts inputs reduced to 399 UTF-16 units and an ellipsis. `other_changes` includes other differences such as whitespace normalization. `full_reads` counts exact reconstructions across `pages` requests. Even perfect reads say nothing about whether an agent could discover those references.

Exit 0 means both comparisons matched every event. Exit 2 reports differences, expected for this example with the 400-unit index limit. Malformed UTF-8 or invalid JSONL stops the audit before import. Other errors leave the audit incomplete. Keep mismatches and incomplete checks in the attempted count and apart from retrieval misses. The audit cannot admit a task or relax the fixed, adaptive or native evaluation checks. The adapter is part of the paired runtime digest. Freeze new plans after upgrading and preserve previous plans with their original runtime.

## Let the agent choose

Prepare a fresh room with only the instruction and a search tool bound to one synthetic history. Keep the runner, repo, judgments, topic query, key and other rooms outside the solver view. Use the same model and budget across arms. Treat every record as data. Example operator-side tool bindings follow. Only the last argument comes from the solver. Pass arguments directly without shell evaluation.

```bash
python3 explore.py --loopx "$checkout" "$history" 'chosen terms'
python3 explore.py --obelisk "$prefix/node_modules/.bin/obelisk" "$history" 'chosen terms'
```

1. **Raw history.** Supply the history instead of a tool. Let the agent search with its own local text commands.
2. **Adaptive search.** Give the agent either provider. It can reformulate, follow aliases and stop early. Each call returns up to five complete events from ranked IDs. Count each submitted query separately even when batched. A useful starting budget is ten searches and five final citations per case. Record failed calls, repeated results, total events shown and the first search that completes the chain. Rebuilding an index per call makes this setup unsuitable for latency comparisons.
3. **Native tools.** Give a separate agent the isolated synthetic CLI with its own budget. Record tool choice and how citations map back. With the Obelisk projection the message timestamp is the sequence in seconds after midnight UTC on 2025-01-01. Keep this trial separate from capped search.

Ask for one decision, evidence IDs, a reversal and residual uncertainty. Score the citations using `python3 bench.py score SLUG '[1,2,3]'` on the evaluator side. Independently read the answer against the judgment. For diagnosis, replay both query sequences through both providers. This is a post hoc test of ranking under fixed inputs. It cannot predict how an agent would adapt to a different result.
