# Build a session retriever

**给出题人和评测者**　这是一道跨阶段工程题。Agent 交付一个可以单独运行的检索器。SessionBench 为它提供开发例、一次阶段反馈和最终验收。工程题本身不参加检索排名。评测者保存第一次和最终提交，在最终提交冻结后才把两个版本放在同一份试卷上比较。允许有依据地保留原方案。

## Assign whole families

Run `python3 build_retriever.py groups`. The [assignment](../challenges/build-retriever/groups.json) selects families for this challenge only. A task's Core, Long or Native panel describes its data. Dimensions describe decision skills. Its family controls overlap. The stage controls who sees it and when. All versions, including short and long variants, move together. Keep the connected groups in [open evaluation](OPEN_EVALUATION.md) together even if they have different family names.

| Stage | What the engineer receives | Operator action |
|---|---|---|
| Develop | Instructions, starter, local check, labeled histories | Allow unrestricted local iteration inside the workspace |
| Checkpoint | Aggregate scores only, once | Seal the module, evaluate fresh families and return only stdout |
| Final | No feedback before both artifacts are frozen | Compare both builds and reference baselines on the same remaining families |

New families start unassigned. A new sibling inherits its family's stage. Before a new cohort, inspect the family roster, panels, dimensions, shared fixes and source overlap. Record the commit and run fingerprint. Changing tasks during a run invalidates it. The default grouping is a **public rehearsal**. Previously exposed data cannot qualify as private confirmation. For confirmation use an isolated operator copy with new, authorized family groups and keep that assignment private.

## Run one challenge

Use a trusted checkout, Python 3.11+, Docker and the pinned Node image. Pull once before going offline. Keep the run directory private.

```bash
docker pull node:24.21.0-bookworm@sha256:3d27e5c11e5786e309ec3e03f93ae536eb36e6e5eb3714d5eb3300a36157add0
run=.local/build-01
python3 build_retriever.py init "$run"
```

Copy **only** the workspace contents into a disposable, offline Node 24 environment. Give the agent [the brief](../challenges/build-retriever/instruction.md) and shell access there. No checkout, Docker socket, other splits, prior chats or judge output. Fix the same model, effort and two stage budgets before comparing engineers. Suggested pilot budget per phase is 40 shell calls, 600 seconds and 16,000 returned characters per call. Record time, tool calls and cache-aware token usage outside the solver. Keep its workspace and notes for the second phase.

Copy the submitted regular file back as `first.mjs`. Review the source for embedded answers, external I/O and fixture detection. Use the operator commands below at the respective handoffs. After the checkpoint give the engineer the aggregate JSON, ask which design to test and collect `last.mjs`. Preserve all negative results.

```bash
python3 build_retriever.py checkpoint "$run" first.mjs
# Resume the same engineering task, then collect the final artifact.
python3 build_retriever.py final "$run" last.mjs
```

Each module receives a single unlabeled history per fresh container. Only the operator has the judgment. The five-event answer budget measures the delivered retriever at a fixed cutoff. The engineer can explore the development set freely. Review submissions before execution. This is a cooperative research harness. Never run untrusted submissions on a sensitive host.

Compare complete families first, then the mean of per-family evidence recall. Within a family average the individual case recalls. A family needs every variant complete. Empty, invalid, timed out or crashing outputs cannot earn credit. Recent, literal and BM25 (query plus handoff) run on the same cases. The operator retains per-case diagnostics under each stage, including source family, panel and dimensions. A checkpoint score and a final score use different panels. Use the final replay of both builds for longitudinal change.

A stronger retrieval score is a hypothesis about downstream value. Freeze the winning artifact and test it with fresh agents on independent [repair tasks](EXECUTION.md) before proposing a LoopX change.

## External evaluation packs

Use a reviewed, data-only release outside the public checkout. Keep the
operator run outside both repositories. Pin both commits. The release root
contains only `groups.json` and `tasks/<slug>/` with the four standard task
files. The manifest maps exactly `checkpoint` and `final` to disjoint,
nonempty arrays of family IDs. The operator must independently review
rights, redaction and shared origins. Exact text checks cannot detect
reconstructed siblings or translations.

```bash
python3 build_retriever.py groups --pack "$PACK"
python3 build_retriever.py init "$RUN" --pack "$PACK"
python3 build_retriever.py checkpoint "$RUN" first.mjs --pack "$PACK"
python3 build_retriever.py final "$RUN" last.mjs --pack "$PACK"
```

The development workspace always uses public examples. Supplying a pack
replaces both evaluation stages. The fingerprint binds the pack contents,
so an omitted, changed or invalid pack after initialization cannot silently
fall back to public scores. Inspect groups and per-case reports only on
the operator machine. Do not grant solvers repository access or pass an
external pack into public CI. Use disposable synthetic fixtures for tests.
