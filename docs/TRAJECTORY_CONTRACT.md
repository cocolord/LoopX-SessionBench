# Canonical Trajectory Contract (`loopx_sessionbench_canonical_trajectory_v1`)

This document defines the **model-agnostic, reproducible, privacy-audited trajectory contract** for `LoopX-SessionBench`. It aligns with [EXECUTION.md](EXECUTION.md), [QUALITY_PLAN.md](QUALITY_PLAN.md), [PANELS.md](PANELS.md), [OPEN_EVALUATION.md](OPEN_EVALUATION.md), `audit_shortcuts.py`, and `metrics.py`, and explicitly separates **what belongs in the repository and shared archives** from **what must be derived per model at training time**.

## 1. Two-Layer Separation (Model-Agnostic vs Model-Specific)

| Layer | Where It Lives | Allowed Contents | Forbidden Contents |
|---|---|---|---|
| **Canonical Trajectory** (`loopx_sessionbench_canonical_trajectory_v1`) | Public-safe synthetic fixtures in this repo; private verified corpora outside git | `tools` JSON Schema, canonical `messages` (`system`/`user`/`assistant`/`tool`), `provenance`, `integrity`, `verification`, `token_accounting` (separating `prompt_tokens`, `cache_read_tokens`, `completion_tokens`, `thinking_tokens`), optional separated `reasoning_traces`, `privacy_audit` | `input_ids`, `attention_mask`, `loss_mask`, `labels`, `token_type_ids`, `<\|im_start\|>`, `<\|im_end\|>`, `<tool_call>`, `</tool_call>`, `<\|eot_id\|>`, `<think>` wrapper tags in `assistant.content`, local home paths, credentials, private/unverified trajectories |
| **Model-Specific Training Derivation** | Training script / local experiment workspace at train time | Tokenizer encoding, model chat template (`apply_chat_template`), `<think>` handling, assistant-only `loss_mask`, sequence packing, `max_seq_len` filtering | Freezing one model's token IDs, loss masks, or chat template back into the canonical benchmark archive |

One verified canonical trajectory file can therefore be reused across Qwen, DeepSeek, Llama, and other models simply by deriving each model's template and tokenizer outputs at training time.

## 2. Alignment With Native Rules & Quality Plan

For `Native` executable repair pairs (see [EXECUTION.md](EXECUTION.md) and [QUALITY_PLAN.md](QUALITY_PLAN.md)):
- Record the **4-way independent verifier outcomes**:
  - `oracle`: `regression=True`, `behavior=True`, `canary=True`, `evidence=True`, `full=True`
  - `swap` (sibling history patch): `behavior=False`
  - `base` (unpatched checkout): `regression=False`
  - `missing_evidence` (dropped supporting event): `evidence=False`
- Screen the underlying task pair against position and formatting shortcuts with `audit_shortcuts.py` and keep task-family lineage clean across splits.
- Preserve **provenance** (`harness`, `teacher_model`, `source_run`, optional `conversation_id`, `raw_instruction_sha256`, `recovered_input_actions`) and **full token accounting** (`prompt_tokens`, `cache_read_tokens`, `completion_tokens`, `thinking_tokens`, `total_tokens`) as distinct fields. Keep old receipts immutable; publish recovered or re-filtered trajectories as a new versioned file with SHA-256 checksums.

## 3. Fail-Closed Integrity Gates

Passing a task verifier alone does **not** certify a trajectory as valid for downstream reuse or SFT supervision. CLI harnesses can display-truncate tool **inputs** (for example, capping a command string at `512` characters followed by `…`) even when the underlying tool executed the full script. Every canonical record must pass:

1. **Input completeness (`check_command_truncation`):** Reject empty commands, trailing `…` display truncation markers, and unclosed heredoc delimiters (`<<'EOF'` without matching `EOF`).
2. **Output completeness (`check_output_clipping`):** Reject tool outputs marked `truncated=True`, reaching the output cap (`>= 15950` chars by default), or carrying truncation banners.
3. **Tool-call pairing & schema purity:** Every assistant `tool_calls[].id` must be unique and paired 1-to-1 with a `tool` message `tool_call_id` (no orphans, no duplicates, no unanswered calls), use a declared tool name from `tools`, carry a valid JSON object as `arguments`, and end with an `assistant` turn.
4. **Action completeness (Native submissions):** When `require_native_submission=True`, shell tool actions must explicitly reference both `gate.json` and `submit.py` rather than relying on final prose claiming submission.
5. **Privacy & public/private boundary:** Reject local absolute home paths (`/Users/<name>`, `/home/<name>` other than placeholder `/home/sandbox`) and credential/private-key patterns. Never commit private trajectories, raw histories, or training outputs to this repository.
6. **Split isolation (`audit_splits`):** Train and validation splits must have **zero pair overlap** (`pair_overlap == []`). Reports transparently surface `complete_2of2_pairs`, `single_view_pairs`, `by_teacher`, `by_source_run`, `top_teacher_share`, and `single_teacher_dominated`.

## 4. Replay Safety Boundary (No Untrusted Host Execution)

Untrusted trajectory scripts are **never** executed on the host operating system by `trajectory_contract.py`:
- **`--mode plan` (default, zero execution):** Runs fail-closed `static_safety_check` over every command (blocking `../worker`, `/worker/`, `tests/key.json`, `verify.py`, `/solution/`, local home paths, `rm -rf /`, `sudo`, `curl`, `wget`, `ssh`, `git push`, `gh`) and emits a deterministic replay plan (`step_count`, `commands_sha256`, `host_execution_blocked=True`).
- **`--mode docker` (hardened container isolation):** Requires an explicit `--docker-image`, copies `--workdir` into a fresh temporary directory (never mutating the caller's directory), and runs each statically-cleared command inside:
  - `--rm --network=none --cap-drop=ALL --security-opt=no-new-privileges --read-only`
  - `--pids-limit=64 --memory=256m --tmpfs /tmp:rw,noexec,nosuid,size=16m --user 65534:65534`
  - `-v <tmp_copy>:/work -w /work -e HOME=/tmp -e PYTHONDONTWRITEBYTECODE=1`
- Any other replay mode (such as `host` or `local`) is rejected fail-closed with `unsupported_replay_mode_host_exec_forbidden`.
- **Residual risk note:** Static regex checks catch common mistakes and unsafe commands before launch, not adversarial obfuscation. Always rely on the container/sandbox boundary (`--mode docker` with `--network=none` and unprivileged user) when replaying untrusted trajectories.

## 5. Reproducible CLI Usage

Zero third-party dependencies (Python 3.10+ standard library only):

```bash
# Validate a canonical JSON or JSONL file (exits non-zero on any failure)
python3 trajectory_contract.py validate tests/fixtures/trajectory_contract/valid_native_canonical.json

# Audit train/valid pair isolation and teacher/source distribution
python3 trajectory_contract.py audit-split --train train.jsonl --valid valid.jsonl

# Deterministically normalize raw traces into canonical v1 JSONL + SHA-256 manifest
python3 trajectory_contract.py export --input raw.jsonl --output canonical.jsonl --manifest manifest.json

# Static-safety check + deterministic plan (zero host execution)
python3 trajectory_contract.py replay-check --mode plan --trajectory tests/fixtures/trajectory_contract/valid_native_canonical.json

# Hardened isolated Docker replay (never mutates --workdir)
python3 trajectory_contract.py replay-check --mode docker --docker-image alpine:3.20 --trajectory trace.json --workdir /path/to/sandbox
```

## 6. Model-Specific Derivation Checklist (Outside This Repository)

When deriving training tensors for a specific model:
1. Apply that model's tokenizer and chat template strictly at training time.
2. Keep `reasoning_traces` optional/separated so non-thinking instruct models stay free of stray `<think>` tags.
3. Apply `loss_mask=1` only to supervised assistant spans, then **decode `loss_mask=1` token spans back to text and parse tool-call JSON** to verify zero truncated commands, zero malformed calls, and `100%` presence of required submission actions before starting training.
