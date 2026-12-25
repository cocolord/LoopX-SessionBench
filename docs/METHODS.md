# Would a past observation change the next check?

A relay failed this morning. A board is blank at noon. Would you inspect delivery or the display? A receipt showing that the board set aside the noon frame changes which check to make before the next transmission. A working clock does little to help.

**给出题 Agent**　从真实轨迹中切出一个接手时刻。先写当时仍说得通的两种解释，再找能排除其中一种的旧证据。换场景重写后，拿掉证据、加一条更新的同词干扰，再看合理行动如何变化。给独立读者的题面不要带上这份指南。找得到、用得对、最终做得更好，分开验收。

Use this worksheet with the [contribution guide](../CONTRIBUTING.md). The two worked examples are retrospective, synthetic development cases. They compress long work into short histories and cannot estimate how often these failures occur.

## Decide what would disprove the case

Have the author and their agent fill in the following **locally** before writing JSON. Keep the source and cutoff in the [private record](OPEN_EVALUATION.md#decide-what-can-leave-the-machine).

| Question | What to write down | Reason to stop or reclassify |
| --- | --- | --- |
| How did this moment enter the sample? | Authorized window, eligible handoffs, sampling rule, number screened and rejected, family split and prior exposure | A memorable failure found after seeing the outcome is useful for development. A prevalence estimate needs a sampling frame that also includes routine successes. |
| What could a successor know? | Frozen request, state, tools, remaining budget and two competing explanations before the action | The only deciding fact came from a later user clarification, hidden test or fix. |
| What is worth retrieving? | One observable fact, its scope, the wasted check it could avert and a condition that would justify repeating it | The handoff already settles the choice, or both views support the same equally good action. Keep such moments for a separate no-benefit study. |
| What would count as success? | A feasible check, an equivalent alternative, a tempting wrong check and a result that would reverse the choice | The rubric rewards a phrase, a preferred command or an unsupported final diagnosis. |

[James Zhu's trace-to-task walkthrough](https://x.com/JamesZhu1102/status/2126350662892138733) motivates cutting before the mistake and checking solvability. For a future executable replay, restore the pinned starting state twice. Show that a valid solution passes and a plausible incomplete one fails the independent verifier. Test an alternative valid solution too. Inspect disagreements as in [SWE-bench Verified](https://openai.com/index/introducing-swe-bench-verified/). The current JSON supports a next-check exercise only.

## Try to break the contrast

Following [contrast sets](https://aclanthology.org/2020.findings-emnlp.117/), change one observation while preserving the surrounding task. Write both views from scratch in a different domain. Recheck the causal order and disclosure risk after rewriting.

| Probe | Expected result | If it fails |
| --- | --- | --- |
| Handoff alone | Both explanations remain possible. | Strip leaked conclusions or drop the pair. |
| Remove the evidence | The keyword still hits. The specific inference loses support. | Check for a second clue, an unnatural control or a giveaway in the exit status. |
| Append a later, irrelevant match | Within the retrieval budget the older evidence can still be found. The justified action stays the same. | Inspect ranking and truncation before changing the rubric. |
| Invert only the checker's expected labels | A claim of evidence in the removal view fails when checked against its actual text. | Audit the checker for an always-pass or hit-count shortcut. |
| Change the scope of the evidence | The reader should question whether it applies. | Tighten the rubric if it rewards trusting any old observation. |

Check whether length, wording or a filename gives away the arm. A matching character count removes one cheap cue. It cannot establish semantic equivalence. The offline check tests exact spans. Reader judgments remain separate.

## Calibrate on two examples

These examples use the first replacement in each case. Resolve scope across the four observations before choosing a check. A single matching line cannot establish which version went live.

| Public family | Justified check with evidence | Justified check with the control | Challenge the rubric |
| --- | --- | --- | --- |
| [Tide board](../tasks/harbour-reading/) | Trace the active subscription through its dispatch ticket and signed slot index. Check scale validation for the received frame. | Check relay egress for the active ticket. Only the shadow arrived. | A ticket can be allocated before transmission. Reject a restart based solely on a failed poll. |
| [Gallery layout](../tasks/gallery-walk/) | The committed slot still has the reference coordinates. Inspect the importer decisions for that mesh. | The loaded positions match the signed proposal. Inspect the solver trace for an equal route. | A successful build can produce two meshes. Check the committed mount, excluding the aborted attempt. |

Use the [author commands](../CONTRIBUTING.md#3-verify-the-case) and the [isolated reader procedure](../REVIEWING.md#independent-challenge). Record one action and its justification per reader before revealing the key. If both choose to inspect the same map for equally good reasons, record that objection even when retrieval passed. A disagreement between two people can reflect reader differences. Repeat with fresh readers before claiming discrimination. [METR's HCAST announcement](https://x.com/METR_Evals/status/1901702886406656144) illustrates human calibration. Record actual time separately if making difficulty claims.

## Keep a changed test separate from a changed system

- **Review the measurement.** Inspect successes and failures for shortcuts and false rejections, as recommended in [Anthropic's agent evaluation guide](https://www.anthropic.com/research/demystifying-evals-for-ai-agents). Ask a second contributor to adjudicate rubric changes. Version the case, rubric and provider separately. When a rubric changes, score the old and new systems on the same shared cases under the revised rubric. Report the effect of rescoring the unchanged system separately.
- **Test the right intervention.** Removing evidence changes the task. Enabling retrieval changes the system. For a private study hold the underlying history fixed across arms. Compare state alone, bounded search, a verified excerpt without the fix and the authorized full-history ceiling under [the study protocol, sections 5–9](https://github.com/loopx-project/loopx/blob/main/docs/architecture/rfcs/session-retrieval-benchmark-study-v0.md). An excerpt advantage with no search advantage warrants checking query uptake and returned evidence before blaming reasoning.
- **Count independent work.** Keep retries, paraphrases and seeds together. Report both family and decision counts. Preselect one paired decision per independent family for an ordinary paired binary test, or account for clustering when retaining multiples. Resample whole families together across arms for intervals. [Miller's analysis](https://arxiv.org/html/2411.00640v1) explains why correlated questions overstate precision when counted separately. Two public pairs support no uplift estimate.

Adapted for standalone use from [LoopX M4](https://github.com/loopx-project/loopx/blob/6a1a018d142280429fae954bd2e19ef4f8655762/benchmark/microbench/m4_cases/METHODS.md), Apache-2.0.
