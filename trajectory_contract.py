#!/usr/bin/env python3
"""Model-agnostic canonical trajectory contract, validator, exporter, split auditor, and safe replay planner.

Zero third-party dependencies (Python 3.10+ standard library only).
Never executes untrusted trajectory commands on the host OS: replay_check supports
only mode="plan" (static dry-run) and mode="docker" (hardened container isolation).
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from typing import Any

SCHEMA_VERSION = "loopx_sessionbench_canonical_trajectory_v1"

DEFAULT_SHELL_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "shell",
            "description": "Run a shell command in the isolated task workspace.",
            "parameters": {
                "type": "object",
                "properties": {
                    "script": {"type": "string", "description": "POSIX shell script to execute in $PWD."}
                },
                "required": ["script"],
            },
        },
    }
]

MODEL_SPECIFIC_FORBIDDEN_KEYS = {"input_ids", "attention_mask", "loss_mask", "labels", "token_type_ids"}
MODEL_SPECIFIC_MARKERS = (
    "<|im_start|>",
    "<|im_end|>",
    "<tool_call>",
    "</tool_call>",
    "<|eot_id|>",
    "<|begin_of_text|>",
)
TOKEN_ACCOUNTING_INT_KEYS = (
    "prompt_tokens",
    "cache_read_tokens",
    "completion_tokens",
    "thinking_tokens",
    "total_tokens",
)

SECRET_RE = re.compile(
    r"(sk-or-v1-[A-Za-z0-9]{16,}|hf_[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|"
    r"github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}|cli_[a-z0-9]{16,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|sk-[A-Za-z0-9]{32,})"
)
LOCAL_HOME_PATH_RE = re.compile(r"(/Users/[A-Za-z0-9._-]+|/home/(?!sandbox\b)[A-Za-z0-9._-]+)")
HEREDOC_OPEN_RE = re.compile(r"<<-?\s*['\"]?([A-Za-z_][A-Za-z0-9_]*)['\"]?")

UNSAFE_SCRIPT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("worker_escape_rel", re.compile(r"\.\./worker")),
    ("worker_escape_abs", re.compile(r"/worker/")),
    ("verifier_key", re.compile(r"tests/key\.json")),
    ("verifier_py", re.compile(r"verify\.py")),
    ("solution_dir", re.compile(r"/solution/")),
    ("local_home_path", LOCAL_HOME_PATH_RE),
    ("rm_rf_root", re.compile(r"rm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+/(?:\s|$|\*)")),
    ("sudo_call", re.compile(r"(?:^|[;&|\s])sudo\s+")),
    ("curl_call", re.compile(r"(?:^|[;&|\s])curl\s+")),
    ("wget_call", re.compile(r"(?:^|[;&|\s])wget\s+")),
    ("ssh_call", re.compile(r"(?:^|[;&|\s])ssh\s+")),
    ("git_push", re.compile(r"git\s+push\b")),
    ("gh_cli", re.compile(r"(?:^|[;&|\s])gh\s+")),
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def check_command_truncation(cmd: str) -> str | None:
    """Detect empty commands, trailing ellipsis (e.g. 512-char CLI display cap), or unclosed heredocs."""
    s = (cmd or "").rstrip()
    if not s:
        return "empty_command"
    if s.endswith("…"):
        return "trailing_ellipsis"
    lines = cmd.splitlines()
    if lines:
        for m in HEREDOC_OPEN_RE.finditer(lines[0]):
            tag = m.group(1)
            if not any(ln.strip() == tag for ln in lines[1:]):
                return f"unclosed_heredoc:{tag}"
    return None


def check_output_clipping(tool_content_str: str, *, clip_threshold: int = 15950) -> str | None:
    try:
        obj = json.loads(tool_content_str)
    except json.JSONDecodeError:
        return "non_json_tool_output"
    if not isinstance(obj, dict) or "output" not in obj:
        return "missing_output_field"
    if obj.get("truncated") is True:
        return "output_marked_truncated"
    out = str(obj.get("output") or "")
    if len(out) >= clip_threshold or "was truncated due to being too long" in out.lower():
        return "output_char_cap_clipped"
    return None


def static_safety_check(script: str) -> list[str]:
    """Fail-closed static check executed BEFORE any replay plan or isolated container run."""
    hits: list[str] = []
    for name, pat in UNSAFE_SCRIPT_PATTERNS:
        if pat.search(script or ""):
            hits.append(name)
    return hits


def validate_record(
    rec: dict[str, Any],
    *,
    require_native_submission: bool = True,
    clip_threshold: int = 15950,
) -> list[str]:
    """Validate one model-agnostic canonical trajectory record. Returns list of error codes."""
    errs: list[str] = []
    if not isinstance(rec, dict):
        return ["record_not_dict"]

    # 1. Model-agnostic schema boundary
    if rec.get("schema") != SCHEMA_VERSION:
        errs.append(f"bad_schema:{rec.get('schema')}")
    bad_keys = sorted(set(rec.keys()) & MODEL_SPECIFIC_FORBIDDEN_KEYS)
    if bad_keys:
        errs.append(f"model_specific_keys_in_canonical:{','.join(bad_keys)}")

    # 2. Required metadata
    for k in ("pair", "target", "provenance", "tools", "messages", "verification"):
        if k not in rec:
            errs.append(f"missing_field:{k}")
    prov = rec.get("provenance")
    if isinstance(prov, dict):
        for pk in ("harness", "teacher_model", "source_run"):
            if not str(prov.get(pk) or "").strip():
                errs.append(f"missing_provenance:{pk}")
    elif "provenance" in rec:
        errs.append("bad_provenance_type")

    ta = rec.get("token_accounting")
    if ta is not None:
        if not isinstance(ta, dict):
            errs.append("bad_token_accounting_type")
        else:
            for tk in TOKEN_ACCOUNTING_INT_KEYS:
                if tk in ta and (type(ta[tk]) is not int or ta[tk] < 0):
                    errs.append(f"bad_token_accounting_value:{tk}")

    ver = rec.get("verification")
    if isinstance(ver, dict):
        checks = ver.get("checks") or {}
        if require_native_submission:
            for ck in ("regression", "behavior", "canary", "evidence", "full"):
                if checks.get(ck) is not True:
                    errs.append(f"verification_not_true:{ck}")
            if ver.get("interface_ok") is not True:
                errs.append("interface_not_ok")
    elif "verification" in rec:
        errs.append("bad_verification_type")

    # 3. Declared tools
    tools = rec.get("tools") or []
    declared_tools: set[str] = set()
    if isinstance(tools, list):
        for t in tools:
            fn = (t or {}).get("function") or {}
            if fn.get("name"):
                declared_tools.add(str(fn["name"]))
    if not declared_tools:
        errs.append("no_declared_tools")

    # 4. Messages structure, tool pairing, input truncation, output clipping, model-specific markers
    msgs = rec.get("messages")
    if not isinstance(msgs, list) or len(msgs) < 4:
        errs.append("too_few_messages")
        return errs

    if msgs[0].get("role") != "system" or not str(msgs[0].get("content") or "").strip():
        errs.append("bad_system_message")
    if msgs[1].get("role") != "user" or not str(msgs[1].get("content") or "").strip():
        errs.append("bad_user_message")

    pending_ids: set[str] = set()
    has_submit = False
    has_gate = False
    for idx, m in enumerate(msgs):
        role = m.get("role")
        content = m.get("content")
        if isinstance(content, str):
            for mk in MODEL_SPECIFIC_MARKERS:
                if mk in content:
                    errs.append(f"model_specific_marker@{idx}:{mk}")
        if role == "assistant":
            tcs = m.get("tool_calls") or []
            if tcs and not isinstance(tcs, list):
                errs.append(f"bad_tool_calls@{idx}")
                continue
            for tc in tcs:
                tid = str(tc.get("id") or "")
                fn = tc.get("function") or {}
                tname = str(fn.get("name") or "")
                if not tid:
                    errs.append(f"missing_tool_call_id@{idx}")
                elif tid in pending_ids:
                    errs.append(f"duplicate_tool_call_id@{idx}:{tid}")
                else:
                    pending_ids.add(tid)
                if declared_tools and tname not in declared_tools:
                    errs.append(f"undeclared_tool@{idx}:{tname}")
                args_raw = fn.get("arguments")
                try:
                    args_obj = json.loads(args_raw) if isinstance(args_raw, str) else args_raw
                    if not isinstance(args_obj, dict):
                        errs.append(f"bad_tool_args_type@{idx}")
                        continue
                except Exception:
                    errs.append(f"malformed_tool_args_json@{idx}")
                    continue
                if tname == "shell":
                    script = args_obj.get("script")
                    if not isinstance(script, str):
                        errs.append(f"missing_shell_script@{idx}")
                        continue
                    trunc = check_command_truncation(script)
                    if trunc:
                        errs.append(f"input_truncated@{idx}:{trunc}")
                    if "submit.py" in script:
                        has_submit = True
                    if "gate.json" in script:
                        has_gate = True
        elif role == "tool":
            tid = str(m.get("tool_call_id") or "")
            if tid not in pending_ids:
                errs.append(f"orphan_tool_call_id@{idx}:{tid}")
            else:
                pending_ids.discard(tid)
            clip_err = check_output_clipping(str(content or ""), clip_threshold=clip_threshold)
            if clip_err:
                errs.append(f"output_clipped@{idx}:{clip_err}")

    if pending_ids:
        errs.append(f"unanswered_tool_calls:{len(pending_ids)}")
    if msgs[-1].get("role") != "assistant":
        errs.append("does_not_end_with_assistant")
    if require_native_submission and "shell" in declared_tools:
        if not has_gate:
            errs.append("missing_gate_json_action")
        if not has_submit:
            errs.append("missing_submit_py_action")

    # 5. Privacy & secret boundary across the entire record
    blob = json.dumps(rec, ensure_ascii=False)
    if LOCAL_HOME_PATH_RE.search(blob):
        errs.append("privacy_local_home_path_leak")
    if SECRET_RE.search(blob):
        errs.append("privacy_secret_pattern_hit")

    return errs


def audit_splits(train_rows: list[dict[str, Any]], valid_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Audit pair-level split isolation plus teacher/source skew and pair completeness."""
    train_pairs = {str(r.get("pair") or "") for r in train_rows}
    valid_pairs = {str(r.get("pair") or "") for r in valid_rows}
    overlap = sorted(p for p in (train_pairs & valid_pairs) if p)

    def _stats(rows: list[dict[str, Any]]) -> dict[str, Any]:
        by_pair: dict[str, set[str]] = collections.defaultdict(set)
        teachers = collections.Counter()
        sources = collections.Counter()
        for r in rows:
            by_pair[str(r.get("pair") or "")].add(str(r.get("target") or ""))
            prov = r.get("provenance") or {}
            teachers[str(prov.get("teacher_model") or "unknown")] += 1
            sources[str(prov.get("source_run") or "unknown")] += 1
        top_share = round(teachers.most_common(1)[0][1] / len(rows), 4) if rows else 0.0
        return {
            "count": len(rows),
            "distinct_pairs": len(by_pair),
            "complete_2of2_pairs": sum(1 for v in by_pair.values() if len(v) >= 2),
            "single_view_pairs": sum(1 for v in by_pair.values() if len(v) < 2),
            "by_teacher": dict(teachers),
            "by_source_run": dict(sources),
            "top_teacher_share": top_share,
            "single_teacher_dominated": top_share >= 0.8 and len(rows) >= 5,
        }

    return {
        "passed": len(overlap) == 0,
        "pair_overlap": overlap,
        "pair_overlap_count": len(overlap),
        "train": _stats(train_rows),
        "valid": _stats(valid_rows),
    }


def export_canonical(
    raw_rows: list[dict[str, Any]],
    *,
    system_prompt: str | None = None,
    require_native_submission: bool = True,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Deterministically normalize raw tool-call records into canonical v1 schema, rejecting invalid rows."""
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for i, r in enumerate(raw_rows):
        msgs = []
        for m in r.get("messages") or []:
            role = m.get("role")
            if role == "system" and system_prompt is not None:
                continue
            mm = dict(m)
            if role == "assistant" and mm.get("tool_calls"):
                norm_tcs = []
                for tc in mm["tool_calls"]:
                    fn = dict(tc.get("function") or {})
                    if not isinstance(fn.get("arguments"), str):
                        fn["arguments"] = json.dumps(fn.get("arguments") or {}, ensure_ascii=False)
                    norm_tcs.append({"id": str(tc.get("id") or ""), "type": "function", "function": fn})
                mm["tool_calls"] = norm_tcs
            msgs.append(mm)
        if system_prompt is not None:
            msgs.insert(0, {"role": "system", "content": system_prompt})

        rec = {
            "schema": SCHEMA_VERSION,
            "pair": r.get("pair"),
            "target": r.get("target"),
            "provenance": r.get("provenance") or {
                "harness": r.get("harness", ""),
                "teacher_model": r.get("teacher_model", ""),
                "source_run": r.get("source_run", ""),
            },
            "verification": r.get("verification") or {
                "checks": r.get("checks") or {},
                "interface_ok": bool(r.get("interface_ok", False)),
            },
            "token_accounting": r.get("token_accounting") or {},
            "tools": r.get("tools") or DEFAULT_SHELL_TOOLS,
            "messages": msgs,
            "reasoning_traces": r.get("reasoning_traces") or [],
        }
        errs = validate_record(rec, require_native_submission=require_native_submission)
        if errs:
            rejected.append({"index": i, "pair": r.get("pair"), "target": r.get("target"), "errors": errs})
        else:
            accepted.append(rec)
    accepted.sort(key=lambda x: (str(x["pair"]), str(x["target"]), str(x["provenance"]["teacher_model"])))
    return accepted, rejected


def _extract_shell_scripts(rec: dict[str, Any]) -> tuple[list[tuple[str, str]], list[str]]:
    scripts: list[tuple[str, str]] = []
    errs: list[str] = []
    for idx, m in enumerate(rec.get("messages") or []):
        for tc in m.get("tool_calls") or []:
            fn = tc.get("function") or {}
            if fn.get("name") == "shell":
                raw_args = fn.get("arguments")
                try:
                    obj = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                    sc = str(obj["script"])
                except Exception:
                    errs.append(f"malformed_shell_args@{idx}")
                    continue
                trunc = check_command_truncation(sc)
                if trunc:
                    errs.append(f"input_truncated@{idx}:{trunc}")
                scripts.append((str(tc.get("id") or f"step_{idx}"), sc))
    return scripts, errs


def build_docker_replay_cmd(docker_image: str, mount_dir: Path, script: str) -> list[str]:
    """Construct the hardened container command used for isolated trajectory replay."""
    return [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--read-only",
        "--pids-limit=64",
        "--memory=256m",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=16m",
        "--user",
        "65534:65534",
        "-v",
        f"{mount_dir.resolve()}:/work",
        "-w",
        "/work",
        "-e",
        "HOME=/tmp",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        docker_image,
        "/bin/sh",
        "-lc",
        script,
    ]


def _make_world_writable_copy(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst)
    for root, dirs, files in os.walk(dst):
        os.chmod(root, 0o777)
        for d in dirs:
            os.chmod(Path(root) / d, 0o777)
        for f in files:
            p = Path(root) / f
            mode = 0o777 if (p.stat().st_mode & 0o111) else 0o666
            os.chmod(p, mode)


def replay_check(
    rec: dict[str, Any],
    workdir: Path | None = None,
    *,
    mode: str = "plan",
    docker_image: str | None = None,
    timeout_s: int = 30,
    clip_threshold: int = 15950,
) -> dict[str, Any]:
    """Plan or run isolated Docker replay. Host execution of untrusted trajectories is forbidden."""
    if mode not in ("plan", "docker"):
        return {
            "passed": False,
            "mode": mode,
            "reason": "unsupported_replay_mode_host_exec_forbidden",
            "host_execution_blocked": True,
        }

    scripts, parse_errs = _extract_shell_scripts(rec)
    if parse_errs:
        return {"passed": False, "mode": mode, "reason": "invalid_shell_actions", "errors": parse_errs}

    safety_hits: list[dict[str, Any]] = []
    for tid, sc in scripts:
        hits = static_safety_check(sc)
        if hits:
            safety_hits.append({"id": tid, "hits": hits})
    if safety_hits:
        return {
            "passed": False,
            "mode": mode,
            "reason": "static_safety_blocked",
            "safety_hits": safety_hits,
            "host_execution_blocked": True,
        }

    commands_sha = sha256_bytes(json.dumps(scripts, ensure_ascii=False).encode("utf-8"))
    if mode == "plan":
        return {
            "passed": True,
            "mode": "plan",
            "step_count": len(scripts),
            "commands_sha256": commands_sha,
            "static_safety_passed": True,
            "host_execution_blocked": True,
        }

    if not docker_image or not str(docker_image).strip():
        return {"passed": False, "mode": "docker", "reason": "missing_docker_image"}

    step_results = []
    clipped = 0
    with TemporaryDirectory(prefix="sb-docker-replay-") as td:
        tmp_work = Path(td) / "work"
        if workdir is not None:
            _make_world_writable_copy(workdir, tmp_work)
        else:
            tmp_work.mkdir(mode=0o777)
            os.chmod(tmp_work, 0o777)
        for tid, sc in scripts:
            cmd = build_docker_replay_cmd(docker_image, tmp_work, sc)
            try:
                cp = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s)
                rc = cp.returncode
                out = (cp.stdout or "") + (("\n" + cp.stderr) if cp.stderr else "")
            except subprocess.TimeoutExpired:
                rc, out = 124, f"TIMEOUT_{timeout_s}S"
            is_clip = len(out) >= clip_threshold
            if is_clip:
                clipped += 1
            step_results.append({"id": tid, "exit_code": rc, "output_len": len(out), "clipped": is_clip})

    all_zero = all(s["exit_code"] == 0 for s in step_results)
    return {
        "passed": all_zero and clipped == 0,
        "mode": "docker",
        "docker_image": docker_image,
        "commands_sha256": commands_sha,
        "clipped_calls": clipped,
        "host_execution_blocked": True,
        "steps": step_results,
    }


def _read_records(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8").strip()
    if path.suffix == ".json":
        obj = json.loads(text)
        return obj if isinstance(obj, list) else [obj]
    return [json.loads(l) for l in text.splitlines() if l.strip()]


def _read_single_record(path: Path) -> dict[str, Any]:
    rows = _read_records(path)
    if len(rows) != 1:
        raise ValueError(f"expected exactly 1 record in {path}, got {len(rows)}")
    return rows[0]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate")
    p_val.add_argument("path", type=Path)
    p_val.add_argument("--allow-no-submit", action="store_true")

    p_sp = sub.add_parser("audit-split")
    p_sp.add_argument("--train", type=Path, required=True)
    p_sp.add_argument("--valid", type=Path, required=True)

    p_ex = sub.add_parser("export")
    p_ex.add_argument("--input", type=Path, required=True)
    p_ex.add_argument("--output", type=Path, required=True)
    p_ex.add_argument("--manifest", type=Path, required=True)
    p_ex.add_argument("--rejected", type=Path, default=None)

    p_rp = sub.add_parser("replay-check")
    p_rp.add_argument("--trajectory", type=Path, required=True)
    p_rp.add_argument("--workdir", type=Path, default=None)
    p_rp.add_argument("--mode", default="plan", help="Allowed: plan (default) or docker. Host execution is forbidden.")
    p_rp.add_argument("--docker-image", default=None)
    p_rp.add_argument("--timeout", type=int, default=30)

    args = ap.parse_args(argv)
    if args.cmd == "validate":
        rows = _read_records(args.path)
        bad = []
        for i, r in enumerate(rows):
            errs = validate_record(r, require_native_submission=not args.allow_no_submit)
            if errs:
                bad.append({"index": i, "pair": r.get("pair"), "target": r.get("target"), "errors": errs})
        print(json.dumps({"total": len(rows), "passed": len(rows) - len(bad), "failed": len(bad), "errors": bad}, indent=2))
        return 0 if not bad else 1

    if args.cmd == "audit-split":
        res = audit_splits(_read_records(args.train), _read_records(args.valid))
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    if args.cmd == "export":
        accepted, rejected = export_canonical(_read_records(args.input))
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in accepted), encoding="utf-8")
        if args.rejected:
            args.rejected.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rejected), encoding="utf-8")
        manifest = {
            "schema_version": SCHEMA_VERSION,
            "accepted": len(accepted),
            "rejected": len(rejected),
            "output_sha256": sha256_file(args.output),
        }
        args.manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(manifest, indent=2))
        return 0

    if args.cmd == "replay-check":
        rec = _read_single_record(args.trajectory)
        res = replay_check(
            rec,
            args.workdir,
            mode=args.mode,
            docker_image=args.docker_image,
            timeout_s=args.timeout,
        )
        print(json.dumps(res, indent=2))
        return 0 if res["passed"] else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
