# Open evaluation for session retrieval

**Does access to history help an agent choose a better next action and finish more work under the same budget?**

Anyone can run the [public examples](../README.md), contribute a [Core, Long or Native task](PANELS.md) with their agent or challenge a case independently. Keep confirmatory evaluation separate.

**中文摘要**　公开评测协议、运行器、开发题和复现步骤。Native 可提交已获再分发授权且完成脱敏的真实事件。原件与盲测题留在贡献者本机。先按任务家族划分用途，再让 Agent 出题。作者和挑战者轮换，分别检查能否找到证据、证据是否改变决策、最终交付是否改善。公开题不计入盲测，跨机器汇总前先复核可比性与披露范围。

## Decide what can leave the machine

| Material | Handling |
| --- | --- |
| Protocol, runner, scoring rules and provider adapters | Publish reviewable code, versioned instructions and synthetic controls. Document defaults, dependencies and known limitations. |
| Public development families | Submit one invented [evidence-removal pair](../CONTRIBUTING.md#2-build-in-your-fork) and its rubric. The owner reviews the complete diff for disclosure rights and re-identification risk. |
| Public Native | Publish only a reviewed, rights-cleared redacted event stream and public rubric following [the Native checklist](PANELS.md). Retire the connected family from blind evaluation. |
| Unredacted originals and private evaluation | Keep source traces, mappings, case selection notes, private checkpoints, hidden verifiers, answers and raw outputs on the owner's machine. Never put them in a PR, shared CI, hosted agent transcript or issue attachment. |
| Study results | Share only owner-approved aggregates after review. Include negative results, uncertainty and coverage. Suppress small groups or distinctive combinations that could identify a contributor or project. |

**Assign a family before deriving examples.** A fix, its retries, sibling PRs and rewritten variants stay together. If one variant becomes public, informs tuning or leaks a hidden answer, retire the entire family from blind evaluation. Record the change locally, flag affected comparisons and reserve a new family for future confirmation. Count uncertain overlap as development only.

For example, [the gallery task](../tasks/gallery-walk/) is public. Renaming its rooms or translating its handoff gives another development exercise. A private replication needs a separately selected problem.

### When a case draws on two histories

Suppose A asks which instrument was calibrated, B asks which shipment was delayed, and C uses both earlier decisions to choose a replacement. D uses the same report template for an unrelated incident. If C was used for tuning, holding out B would reuse evidence seen during development, even if the evaluation table now contains only A, B and D.

1. Before assigning splits, the owner locally links cases that reuse a source decision or its evidence. Follow those links through other cases, including earlier drafts used for tuning. A file boundary, session restart or different task name cannot establish independence. A shared template alone does not establish overlap.
2. Keep each connected group in one split. In the example, A, B and C form one development group. D can be assessed separately. Dropping C from the results cannot undo exposure.
3. Count decisions and source groups separately. If scoring only A, B and D, report three decisions from two groups, assuming D is independent. Keep the source map local. Where disclosure is safe, distinguish owner-reported grouping from independent verification.

## Rotate the work

1. **Author and agent.** Choose an authorized source or invent an example. Freeze the prefix before the next action. Explain the plausible wrong turn, what would change the decision and what would make the evidence stale. Use the [agent brief](../skills/loopx-sessionbench/SKILL.md).
2. **Independent challenger.** Give fresh readers one cleared view each. Record their proposed checks before revealing the key. Look for an equally good alternative, a wording shortcut or a missing precondition. Return a short public-safe assessment. Switch roles on the next family.
3. **Maintainer.** Check for family overlap, disclosure risk and reproducibility. Record the panel revision, provider revision and review status. Keep a failed discrimination test as a documented limitation or a candidate for a separate no-benefit panel. Never count it as a positive example.

A useful first batch covers handoff, repeated dead ends, superseded decisions, evidence scattered across sessions and histories that should be ignored. Each handoff can require [one to five observations](MULTIHOP.md). Use the [measurement protocol](METRICS.md) to score an individual removal. Keep no-benefit cases in a separate panel.

## Evaluate locally and compare carefully

| Question | Evidence to collect | Claim boundary |
| --- | --- | --- |
| Can the provider find the evidence? | Fixed query, top-five evidence presence, removal control, scope denials and response budget | This runner checks event retrieval. LoopX M4 checks Workbench provider behavior. |
| Does the evidence change the decision? | Independent next actions, justified retries, stale evidence followed or rejected | Reader challenges screen cases. Measuring model behavior requires actual runs. |
| Does retrieval improve delivery? | Independent task verification, failures, timeouts, cache-aware token use, latency and cost | Requires paired execution from the same checkpoint and budget. |

For a future multi-machine pilot, agree on a study plan under section 6 of the [study RFC](https://github.com/loopx-project/loopx/blob/main/docs/architecture/rfcs/session-retrieval-benchmark-study-v0.md) before opening held-out families. Pin the runner, model, prompt mode, provider, primary outcome, budget, stopping rule and exclusion criteria. Each owner reviews the code and runs it in isolation with only the authorized inputs. Disable external access by default. Skip a private run if its provider would receive data outside the approved scope.

Run a shared synthetic calibration case first. Then pair control and retrieval locally, randomize order and reset state between runs. Include all assigned decisions, even zero-query runs. Compare paired differences within each family. Keep public and private panels separate. Report incompatible setups separately. Never average machine-level percentages without their denominators.

LoopX users can use the [benchmark toolkit](https://github.com/loopx-project/loopx/blob/main/loopx/capabilities/benchmark_toolkit/README.md) for local study records. A proposed public summary includes the study and revision identifiers, settings, family and decision counts, paired outcomes, costs, missing observations, uncertainty and limitations. Label owner-reported results separately from independent reproductions. A digest binds a record to a revision. It cannot certify private evidence or authorize publication.

Adapted for standalone use from [LoopX M4](https://github.com/loopx-project/loopx/blob/6a1a018d142280429fae954bd2e19ef4f8655762/benchmark/microbench/m4_cases/OPEN_EVALUATION.md), Apache-2.0.
