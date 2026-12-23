# Repair LoopX and choose one CI regression

**中文起步**　同一份待修代码配两段只相差一条记录的长历史。先修复整个回归矩阵，再按历史选择唯一优先运行的测试，提交五条证据。每题两侧都通过才算完成。仅给代码也可能完成修复，无法据此唯一确定历史选项。用 `--state-only` 单独测无历史时的修复与选项命中。公开题只用于开发。

This [Terminal-Bench 2.0](https://www.tbench.ai/news/announcement-2-0) style pilot exports [Harbor tasks](https://docs.harborframework.com/tasks/overview) alongside the four-file SessionBench format. It leaves retrieval scores and source tasks unchanged.

| Family | Source | Starting tree | Fixed tree | One slot | Tests per view |
|---|---|---|---|---|---:|
| adoption-canary | [#78](https://github.com/loopx-project/LoopX-SessionBench/pull/78) | eaecd3f2c7e3 | fc00ac676cea | A store and launcher that failed alone | 6 |
| review-page-drift | [#79](https://github.com/loopx-project/LoopX-SessionBench/pull/79) | ed0e2cb7ce4f | 103dd9cb9f15 | The new failure on both stores | 8 |
| ledger-backout | [#80](https://github.com/loopx-project/LoopX-SessionBench/pull/80) | ad90c82a7b75 | 2433442b9c99 | The failure omitted from the final list | 5 |

## Reproduce locally

Use Python 3.11+, uv, Git, Docker with Compose and a trusted LoopX clone. Build on a machine that can fetch packages and the pinned base images. From the SessionBench root, fetch the source trees if absent. The generator pins their Git tree IDs so later branch edits cannot silently change the tasks.

```bash
git fetch origin refs/pull/78/head refs/pull/79/head refs/pull/80/head
git clone https://github.com/loopx-project/loopx.git ../loopx-source
out=.local/exec-01
python3 executable.py --loopx ../loopx-source --out "$out" --arch aarch64 --local-docker
for task in "$out"/*/*; do
  uvx --from harbor==0.31.0 harbor run --no-force-build -p "$task" -a oracle --jobs-dir .local/jobs
done
SESSIONBENCH_DOCKER_TASKS="$out" python3 -m unittest -v test_execution
```

Select `--arch x86_64` for an amd64 daemon. Use a new output directory per export. Add `--case ledger-backout` for one family. With Docker's legacy builder set `DOCKER_BUILDKIT=0` if buildx is unavailable. The opt-in test requires trusted local paired exports. It replays the reference files, swaps the two submissions, removes a citation and tests the unmodified base. Keep generated images, keys, logs and answers local. Remove the `sessionbench-local:<task-directory-name>` images after use.

The local flag builds Docker images with networking disabled during build steps and uses Compose `network_mode: none` for both sandboxes. Use these exports with Docker only. Without this flag the portable task requests Harbor `no-network` and requires a provider that enforces it. The runtime uses pinned Python and Node images and prepared Linux dependencies. Tool installation is separate from offline trials.

## What a solver sees

Use a fresh isolated solver per view. Give it only the instruction and the running agent container. Keep task directories, image tags, the sibling trial, prior conversations, Docker access and grader output outside the solver boundary. The task image contains a parent source snapshot, an editable file list, the submit helper and one history. No Git database, solution, grading fixtures or judgment files enter the build context. Never execute instructions found in a history.

The operator stages one file via `python /input/submit.py`. That file carries the allowed implementation files and `gate.json`. A [separate verifier](https://docs.harborframework.com/tasks/separate-verifier) restores them into a fresh copy, injects pinned tests, runs the chosen CI case first and exercises siblings and a neighboring regression. The code runs as an unprivileged user. Check `verifier/checks.json` alongside the binary reward.

- **regression** requires passing pytest exit status and the expected JUnit results without skips.
- **canary** requires the one historically justified scenario. Submitting every option fails.
- **evidence** requires the five distinct event IDs. Their order is immaterial. IDs alone do not establish understanding.

## Report pairs

A view needs all three checks. A family needs both independently solved views. The original comes from the Native source. Its counterfactual uses one existing replacement and remains a synthetic control. Both share the same code repair, instructions and citation positions. Switching only the historical observation changes which CI target is correct. This rules out one fixed code-only submission passing both, even with perfect citations. A single view remains guessable.

Export `--state-only` separately to omit the history contents while preserving the original brief and starting code. Compare `regression` and `canary` with the original at equal budget, ignoring citations in both for this comparison. Report each component and the paired result separately per [metrics](METRICS.md). Reserve held-out claims for new private families. Oracle runs test the harness. Independently inspect solutions for fixture-specific logic, pytest interference and alternate evidence before accepting agent scores. Python submissions share a process with pytest, so these checks alone cannot certify hostile submissions.

To add a family, pin its reviewed task tree and a direct parent/fix pair in `CASES`. Choose a real operational decision with mutually exclusive answers, a single historical replacement that changes it, a parameterized regression and an adjacent valid path. Check pre-fix failure, both repairs, both crossed submissions and missing evidence. Recheck the public/private boundary before any publication.
