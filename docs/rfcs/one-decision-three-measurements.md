# One decision, three measurements

[简体中文](one-decision-three-measurements.zh-CN.md) · [Index](README.md) · **Proposed**

Can an improvement in access to history explain a better repair? Today a retriever can recover the right event, a reader can recommend the wrong action, and a repair can pass a different test. To locate a failure, repeat the same decision at each stage and keep the outcomes separate.

## The experiment

In [review-page-drift](../EXECUTION.md), the release permits one retry. Two development reports tell us which failure appeared on both stores. If a receipt read failed, retrying the page as well can repeat a successful step. Change one report so the page read is implicated instead. Keep the code, brief, permissions, time and verifier fixed. A patch that retries both must fail. A correct CI choice alone cannot certify the patch.

```text
Frozen checkpoint       code · history through cutoff · Goal · authority · budget
                          /                                  \
                 original view                      one changed observation
                          \                                  /
                   each policy independently on both views
                          /                |                 \
               evidence exposed     action and support    verified final artifact
```

### What may be shared?

The operator records one family, checkpoint and intervention before seeing answers. A family stays in one split, including shorter histories and all generated views. Keep the [four task files](../../CONTRIBUTING.md) intact. Use the existing [exporter](../../executable.py), [paired runner](../../paired.py) and [metrics](../METRICS.md). An adapter may feed a microbenchmark. It owns no new answer key.

| Unit | Bind for replay |
| --- | --- |
| Checkpoint | Source revision, family, cutoff, starting tree, goal, authority, budget, allowed tools and verifier revision. Mark missing execution resources explicitly. |
| View | Intervention and exact history bytes. Bind expected action and ordered citations to each view on the judge side. Preserve event order and session identity. Record any loss in a projection. |
| Trial | View, policy bytes, model settings, runner revision, replicate, actual model-visible messages and tool results, observed cost, final artifact digest and verifier receipt. Keep sensitive material local. |

Compare policies **within** a view. Within a policy, vary only the specified factor between views. Swapping a Goal, a permission or a peer assignment is a separate experiment with its own expected behavior. Do not change a permission by rewriting a prompt. Enforce it at the tool boundary. Include an irrelevant edit where the action should stay fixed, a missing fact requiring a check and a contradicted suggestion. Identical visible inputs measure stability. They cannot establish sensitivity to an invisible fact.

### Three questions, three denominators

1. **Access.** Did the reader actually receive the evidence by the budget limit? Separate fixed queries, autonomous retrieval and known-address reads. Record snippets, expanded text, failed queries and post-cutoff rejection. A tool-only projection cannot establish native multi-session performance.
2. **Decision.** On each side, score the action, supporting evidence and reversal condition using the existing rubric. Report both-side success and each component. Keep harmless extra work, missed obligations, permission violations and invalid response formats distinct. Use a state-only control for the value of access. Replay identical excerpts across policies to isolate interpretation. Keep this diagnostic separate from autonomous searches.
3. **Delivery.** Start fresh isolated solvers from the same tree. Run the whole independent verifier on each submitted artifact. Include unchanged-code and crossed-patch controls. Bind all checks to the submitted bytes. Record CI choice, citations and repair separately. If a script builds a patch from a model choice, label that as a policy replay. Only solver-produced repairs count as agent delivery.

Run every assigned trial regardless of earlier scores. Keep failures, timeouts and unavailable stages visible. When no executable checkpoint exists, report delivery as unmeasured. A diagnostic replay and a fresh end-to-end run are different observations. Never pass the judge's retrieval hints, control labels, reference patch or future messages to a solver.

## When would we change a default?

Predeclare the baseline, variants, tolerable regressions, stopping rule, resource caps and tie policy. Interleave matched arms and repeat the incumbent. Report paired wins and losses, actual billed and cached usage where known, time to first verified improvement, total time including failures and human interventions. Average over repeats within tasks and then over independent families. A family reused at three stages contributes one family. Use fresh held-out families and independent review for confirmation. Keep development results separate.

A higher retrieval score with unchanged delivery warrants diagnosis. A cheaper policy needs comparable verified outcomes and preserved authority. A single combined score could hide an unsafe repair. Separate task banks would prevent tracing the same error. Keep the incumbent when evidence is inconclusive.

## Adoption and rollback

Pilot on the three public executable families. Require replayable input digests, aligned evidence on both sides, explicit rejection of swapped receipts, a negative control for leakage and unchanged native scores. Publish only safe aggregate diagnostics. Report unavailable controls and source overlap. Confirm on independent families before making a product recommendation. If any binding fails, quarantine the affected comparisons and replay the original tools from the frozen inputs. The pilot changes no official score, task schema, runtime dependency or leaderboard.
