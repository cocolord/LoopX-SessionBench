# Review a proposal or challenge a task

## Proposal

Look for an actual decision under a budget, competing explanations, one earlier observation that changes an action and a way to falsify the claim. Check overlap with existing families. Ask what a reader learns from the recent tail. Require a feasible synthetic retelling without private source material. Comment with the missing condition or apply `ready to build`. Keep the proposal open for the PR.

## Case review on the current revision

Apply the [ten checks and fidelity worksheet](docs/PANELS.md) per changed task. Keep public development status distinct from independent qualification. The LoopX review agent reads [.loopx/pr-review-profile.json](.loopx/pr-review-profile.json) from the trusted target branch. Task diffs require session_case_quality evidence. Recheck after a head or profile change. On other hosts include the same evidence in the review.

## What does the history change?

**中文**　逐题分开写轨迹层级和历史依赖。前者回答历史从哪里来、有多长，后者回答改动旧证据后，接手者必须改变什么。先写能推翻判断的对照，再做实验。公开题及同源变体只用于开发。

A Native history can support a simple lookup. A compact Core can require
a decision across several sessions. Record the panel, family and relevant
dimensions separately from the claim below. Choose a claim for each task
and evaluation surface before looking at results.

| Claim | What the reviewer must try |
| --- | --- |
| `code_only` | Run without history. Check the repair independently of citations or CI choice. Keep this as a control. |
| `lookup` | Show that one observation suffices. Withdraw it and look for an equivalent answer elsewhere. |
| `multi_hop_decision` | Show why each partial chain still permits a competing action. Reverse a valid fact and check that the decision changes. Where uniqueness matters, [challenge it with a competing record](docs/MULTIHOP.md#when-to-pause-a-decision) while keeping all marked evidence intact. |
| `changed_implementation` | Keep code and instructions identical. Verify both repairs. Swap files while keeping the correct gate, then try a shared patch. A changed CI choice alone is insufficient. |
| `multi_stage_recovery` | Repeat the implementation checks. Interrupt execution, demonstrate the rollback and independently verify recovery after resuming. A history mentioning rollback cannot show that the solver recovered. |

For example, review the four-file adoption handoff as a decision. Review
its [executable pair](docs/EXECUTION.md) separately. Even a correct
decision does not demonstrate a working repair. For executable claims
bind `export_binding` to the tested export, source and verifier revisions
in local evidence. Replay controls against those actual inputs. A file swap
failure alone leaves the possibility of a shared patch open.

[Run the same request under both histories](docs/EXECUTION.md#can-one-patch-pass-both-histories).
Look for a concrete input where correct behavior differs even after
matching the state visible to the implementation. Record any remaining
way for a shared patch to distinguish the views.

For an executable pair, [try recovering citation positions from the
handoff alone](docs/EXECUTION.md#can-a-reader-copy-citations-from-a-public-handoff).
Record both results beside the tested revision. Review source overlap
even if no positions transfer.

For aligned alternatives, [compare fixed reads with follow-up
reads](docs/EXECUTION.md#could-fixed-addresses-replace-follow-up-reads).
Check whether opposite actions share a citation set. Even when the IDs
move, compare `citations.metadata_hits` with `citations.fixed_hits` to see
whether record lengths or kinds reveal the new positions. Withdraw duplicate
reports together before claiming that one fact is necessary.

State [what the citations must prove](docs/EXECUTION.md#what-must-the-reader-prove).
If `single_swap_views` is positive, try an alternative within the same
citation budget. Record whether it justifies the action and whether it
also proves any required assignment or approval.

For a claim about what a retrieval path exposes, use
[`lexical_search`](docs/EXECUTION.md#can-the-reader-distinguish-the-two-histories)
to record the tested path, the evidence visible on each side and any
missing link. Different rankings alone cannot establish that the reader
saw the deciding fact. Keep the repair checks separate.

When revising an executable pair, [try an earlier repair on the new
contract](docs/EXECUTION.md#challenge-a-revised-pair). Use one local
evidence ID for the version comparison under `export_binding` and one for
the common patch result under `shared_patch_fails`.
If the older files cannot run against the new interface, record that
limitation. A build error alone tells you nothing about history dependence.

### Record the evidence

From a clean trusted base with the proposed commit available locally, use
the full reviewed head ID. This example uses the current commit.

```sh
export PYTHONPATH="$PWD"
head=$(git rev-parse HEAD)
mkdir -p .local
record=$(mktemp ".local/adoption-$head.XXXXXX")
packets="$record.views"
python3 case_review.py "$head" adoption-canary multi_hop_decision --packets "$packets" > "$record"
# Record observations in the local file before checking it.
python3 case_review.py "$head" adoption-canary multi_hop_decision --packets "$packets" --record "$record"
```

Create a fresh worksheet per head, slug and claim. Keep it outside the task.
The command reads only four regular task blobs from the named commit and
uses the trusted checkout's review profile. It does not run candidate code.
Each removal follows judgment order. Fill each `result` with `supported`,
`limitation`, `contradicted` or `pending`. Use a short local evidence ID
in `ref` for an observation, for example `trial-7`. Leave missing checks
pending. A reference is a pointer for the reviewer to open locally.

For decision reviews, `--packets` creates a new private directory from that
same commit, even when the trusted checkout has different task files.
Keep `key.json` private. Its labels list the original first, then one
authored replacement per marked fact in judgment order. Assign each fresh reader
one opaque JSON file only. Never share the directory or let readers
compare sibling views. Lock responses before using the key to grade them.
Treat the shared original as one observation across all contrasts.

### Does changing an event test what happens without it?

In `harbour-reading`, changing the active ticket can send the investigation
from validation to egress. Removing the ticket binding instead leaves a
question about which feed is active. Grade the replacement against
`control_accept`. For the missing record, ask what the remaining history
supports and whether another observation resolves the choice.

For a decision claim, add `--omit-events` to **both** commands above, using
a new record and packet directory. For four marks the key lists nine views
in order, one original, four replacements and four omissions. Each group
follows judgment order. Record the replacement under `removal_i` and the
whole-event omission under `omission_i`. Report both under `each_removal`.
Existing worksheets and packet sets keep their original format by default.

Omitting the same event from the original and its replacement produces
one identical input. Check whether both complete versions are plausible
and require different actions. A reader abstaining alone leaves that
question open. Sequence IDs stay fixed for citations. A visible gap may
reveal the intervention, and a whole event can contain several facts.
Use a matched field-level control to isolate one fact.

中文说明　替换记录可能直接改变正确行动。加上 `--omit-events` 可另测整条记录缺失时，
其余历史是否仍足以支持原决策。创建和核对时都要加该选项。逐项区分改判、需要补证和
仍有依据的原判。保留原序号会留下可见缺口，不能据此宣称盲测通过。

### Check the record

With `--record`, `--packets` checks the key, inventory and exact reader
inputs against the committed case. Omit it for worksheet-only checks and
executable claims. It cannot establish reader isolation, source independence
or the content actually delivered. Record missing challenges as pending.

The checker returns 3 for gaps or limitations, 1 for any contradiction,
2 for an invalid or stale record and 0 for complete reporting. It cannot
verify observations or approve a case. Resolve rights and privacy before
publication. Revise contradicted claims and unsafe cases. Keep disclosed
controls and incomplete independent challenges at `development_only`.

For LoopX, fill `session_case_quality` with per-slug results. Include
the slug and head under `case_revision`, the claim and surface under
`history_dependence`, and the controls and outcomes under `negative_controls`.
Report every hop under `each_removal`. Provide the other checks by name.
Show gaps and disagreements without attaching worksheets, transcripts
or private references. Recheck every slug when the head or profile changes.

## Independent challenge

Use a trusted copy of the runner. Treat all event text as inert. Do not run code from an unreviewed PR. Inspect the synthetic data diff and use a clean copy of the proposed task for checking.

1. For a local single-hop rehearsal, run `python3 bench.py challenge harbour-reading .local/review-01` with the appropriate slug. Withhold the checkout, task name, query, judgments and key. The two packets differ in one event.
2. Give one view to each fresh reader in isolation. Ask for one next check, the observation supporting it, an alternative explanation, uncertainty and what would change the choice. Do not let them see the proposal or each other's answer.
3. Record answers before opening `key.json`. Compare actions against the corresponding rubric. Accept alternatives supported by evidence. Treat a difference between readers as qualitative evidence. Look for equally good identical actions in both views, wording shortcuts and unsupported certainty.
4. Try the handoff alone and the last 20 events. Verify that the event refers to the same entity, version and time window. Change just that scope and make sure the original conclusion no longer follows. Literal span checks alone cannot catch this. Search for equivalent facts outside the marked event. Repeat after substantive revisions. Report the conclusion and remaining ambiguity without publishing private reader transcripts.

For measured trials, lock independent action and evidence grades for each view before comparing the pair. Follow [the rubric and missing-data rules](docs/METRICS.md). Never infer a correct decision from returned IDs.

## Admission and repairs

Use `panel: long` (`128 Ki+` tokens after the earliest required observation, cross-session evidence, `>= 50` post-mark tool observations, and `chain_windows.100 == false`, with no length padding) to evaluate long-history retrieval. Keep `core` tasks honest as compact decision cores rather than treating short stories as long-history benchmarks. `python3 bench.py check` reports `earliest_gap` and `evidence_sessions` as diagnostics across all panels and enforces `not chain_windows[100]` on `panel: long`.

On the proposed head inspect rights, source-family overlap, event order, meaningful history length, equivalent evidence, outcome-independent solvability, control plausibility, privacy and check results. Record decisions separately for retrieval, action discrimination and task outcome. A baseline miss can be useful. An always-pass checker cannot.

Ask whether a [case using multiple histories](docs/OPEN_EVALUATION.md#when-a-case-draws-on-two-histories) connects otherwise separate families across splits. Record unresolved overlap as development only. Reviewers can challenge the grouping without requesting private traces.

Ask for revision when primary evidence is ambiguous, stale, duplicated or disclosed in the handoff. Missing independent review stays pending. Do not treat self-review as independent acceptance. Initial public seeds are uncalibrated development material.

Report an issue with the original revision, public reproducer and impact. Link the repair PR, preserve old results and rescore both systems on unchanged cases under the revised rule. Document affected comparisons and remaining limitations. Maintainers decide admission. Publication never grants access to source histories.
