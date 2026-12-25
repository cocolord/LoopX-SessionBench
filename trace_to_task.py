"""Offline trace-to-task compiler, commit miner, and external pack builder.

Uses only the Python standard library plus bench.py and private_pack.py.
No network, models, or modifications to existing repository tasks.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import bench
import private_pack

VALID_KINDS = {"request", "note", "tool_result", "handoff"}
PEM_BLOCK_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)
USER_PATH_RE = re.compile(
    r"(?i)(?:/(?:Users|home)/[^\s\"'`,;:\)\]]+|[a-z]:[\\/]Users[\\/][^\s\"'`,;:\)\]]+)"
)
URL_RE = re.compile(r"(?i)https?://[^\s\"'`,;\)\]]+")
EMAIL_RE = re.compile(r"\S+@\S+\.\w+")
KV_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|password|secret|token)(\s*[:=]\s*)\S+"
)
TOKEN_RE = re.compile(r"\b(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{16,}")
REDACT_TOKEN = "[REDACTED]"


def redact_text(text: str) -> str:
    """Deterministically scrub private patterns so bench.PRIVATE finds no match."""
    cleaned = PEM_BLOCK_RE.sub(f"{REDACT_TOKEN}_KEY", text)
    cleaned = USER_PATH_RE.sub(f"{REDACT_TOKEN}_PATH", cleaned)
    cleaned = URL_RE.sub(f"{REDACT_TOKEN}_URL", cleaned)
    cleaned = KV_SECRET_RE.sub(rf"\1\2{REDACT_TOKEN}", cleaned)
    cleaned = TOKEN_RE.sub(REDACT_TOKEN, cleaned)
    cleaned = EMAIL_RE.sub(f"{REDACT_TOKEN}_EMAIL", cleaned)
    # Fail-closed final sweep against bench.PRIVATE verbatim.
    cleaned = bench.PRIVATE.sub(REDACT_TOKEN, cleaned)
    if bench.PRIVATE.search(cleaned):
        raise ValueError("redaction failed to clear bench.PRIVATE")
    return cleaned


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=True,
    )
    return proc.stdout


def _matches_prefix(path: str, prefix: str) -> bool:
    clean = prefix.strip("/")
    return path == clean or path.startswith(clean + "/")


def mine_commits(
    repo: Path | str,
    *,
    limit: int = 20,
    impl_prefix: str = "loopx",
    test_prefix: str = "tests",
    max_impl_files: int = 4,
    max_test_files: int = 4,
    rev: str = "HEAD",
) -> list[dict]:
    """Find non-merge single-parent commits touching both impl and test trees.

    Returns public-safe records with repo-relative paths and Git SHAs only.
    """
    if limit <= 0:
        raise ValueError("limit must be positive")
    repo_path = Path(repo)
    raw = _git(
        repo_path,
        "log",
        "--no-merges",
        "--first-parent",
        "--format=%H%x1f%P%x1f%s",
        rev,
    )
    candidates: list[dict] = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x1f", 2)
        if len(parts) != 3:
            continue
        fix, parents_str, subject = parts
        parents = parents_str.split()
        if len(parents) != 1:
            continue
        base = parents[0]
        diff_files = [
            f.strip()
            for f in _git(
                repo_path, "diff-tree", "--no-commit-id", "--name-only", "-r", fix
            ).splitlines()
            if f.strip()
        ]
        impl_paths = [p for p in diff_files if _matches_prefix(p, impl_prefix)]
        test_paths = [p for p in diff_files if _matches_prefix(p, test_prefix)]
        if (
            1 <= len(impl_paths) <= max_impl_files
            and 1 <= len(test_paths) <= max_test_files
        ):
            candidates.append(
                {
                    "fix": fix,
                    "base": base,
                    "subject": redact_text(subject),
                    "impl_paths": impl_paths,
                    "test_paths": test_paths,
                    "diff_files": diff_files,
                }
            )
            if len(candidates) >= limit:
                break
    return candidates


def _diagnostics(task: dict, history: list[dict], gold: dict) -> dict:
    target = [e["seq"] for e in bench.evidence(gold)]
    ranked = bench.baseline(history, task)
    later_matches = ranked.index(gold["seq"])
    gap = len(history) - gold["seq"]
    session_order: dict[str, int] = {}
    for row in history:
        session_order.setdefault(row["session"], len(session_order) + 1)
    chain_tools_after = sum(
        r["kind"] == "tool_result" for r in history[max(target) :]
    )
    return {
        "panel": bench.panel(task),
        "events": len(history),
        "tools": sum(r["kind"] == "tool_result" for r in history),
        "sessions": len(session_order),
        "required": len(target),
        "gaps": [len(history) - i for i in target],
        "chain_windows": {
            str(k): min(target) > len(history) - k for k in (20, 100, 500, 1000)
        },
        "tail_20": gold["seq"] > len(history) - 20,
        "rank": later_matches + 1,
        "hit_at_5": bench.score(history, ranked[:5], gold),
        "chain_tools_after": chain_tools_after,
    }


def _write_file_0644(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    os.chmod(path, 0o644)


def _normalize_history(raw_history: list[dict]) -> list[dict]:
    if not isinstance(raw_history, list) or not raw_history:
        raise ValueError("history must be a non-empty list")
    rows: list[dict] = []
    for seq, item in enumerate(raw_history, 1):
        if not isinstance(item, dict):
            raise ValueError(f"history row {seq} must be an object")
        session = redact_text(str(item.get("session", ""))).strip()
        kind = str(item.get("kind", "")).strip()
        text = redact_text(str(item.get("text", "")))
        if not session:
            raise ValueError(f"history row {seq} missing session")
        if kind not in VALID_KINDS:
            raise ValueError(f"history row {seq} invalid kind: {kind!r}")
        if not text.strip():
            raise ValueError(f"history row {seq} has empty text after redaction")
        rows.append({"seq": seq, "session": session, "kind": kind, "text": text})
    return rows


def _normalize_judgment(raw_evidence: list[dict]) -> dict:
    if not isinstance(raw_evidence, list) or not (1 <= len(raw_evidence) <= 5):
        raise ValueError("evidence must contain 1 to 5 items")
    primary = raw_evidence[0]
    for key in ("seq", "span", "control_text", "control_accept", "accept", "reject"):
        if key not in primary:
            raise ValueError(f"primary evidence missing {key}")
    gold: dict = {
        "seq": int(primary["seq"]),
        "span": redact_text(str(primary["span"])),
        "accept": redact_text(str(primary["accept"])).strip(),
        "reject": redact_text(str(primary["reject"])).strip(),
        "control_text": redact_text(str(primary["control_text"])),
        "control_accept": redact_text(str(primary["control_accept"])).strip(),
    }
    if len(raw_evidence) > 1:
        links = []
        for idx, item in enumerate(raw_evidence[1:], 1):
            for key in ("seq", "span", "control_text", "control_accept"):
                if key not in item:
                    raise ValueError(f"evidence link {idx} missing {key}")
            links.append(
                {
                    "seq": int(item["seq"]),
                    "span": redact_text(str(item["span"])),
                    "control_text": redact_text(str(item["control_text"])),
                    "control_accept": redact_text(str(item["control_accept"])).strip(),
                }
            )
        gold["links"] = links
    return gold


def _normalize_task(spec: dict, cutoff: int) -> dict:
    dimensions = []
    for item in spec["dimensions"]:
        dimensions.append(
            {
                "id": str(item["id"]).strip(),
                "criterion": redact_text(str(item["criterion"])).strip(),
            }
        )
    task: dict = {
        "family": str(spec["family"]).strip(),
        "query": redact_text(str(spec["query"])).strip(),
        "cutoff": cutoff,
        "dimensions": dimensions,
    }
    if "trajectory" in spec and spec["trajectory"] is not None:
        raw_t = dict(spec["trajectory"])
        trail: dict = {
            "panel": str(raw_t["panel"]).strip(),
            "preserved": redact_text(str(raw_t["preserved"])).strip(),
            "changes": redact_text(str(raw_t["changes"])).strip(),
            "competing_seq": int(raw_t["competing_seq"]),
            "reversal": redact_text(str(raw_t["reversal"])).strip(),
        }
        if trail["panel"] == "native":
            trail["redistribution"] = str(raw_t.get("redistribution", "")).strip()
            trail["redaction"] = redact_text(str(raw_t.get("redaction", ""))).strip()
        task["trajectory"] = trail
    return task


def compile_spec(
    specs: dict | list[dict],
    out_root: Path | str,
    *,
    enforce_long_gap_100: bool = True,
) -> dict:
    """Compile one or more task specs into bench-validated 4-file directories."""
    items = [specs] if isinstance(specs, dict) else list(specs)
    root = Path(out_root)
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    accepted: list[dict] = []
    rejected: list[dict] = []

    for spec in items:
        slug = str(spec.get("slug", "")).strip() if isinstance(spec, dict) else ""
        folder = root / slug if slug else None
        created = False
        try:
            if not isinstance(spec, dict):
                raise ValueError("task spec must be a JSON object")
            for key in ("slug", "family", "instruction", "query", "dimensions", "history", "evidence"):
                if key not in spec:
                    raise ValueError(f"missing spec field: {key}")
            bench.require(
                bench.NAME.fullmatch(slug) and len(slug) <= 64,
                "use a lowercase slug with hyphens",
            )
            folder = root / slug
            if folder.exists():
                raise ValueError(f"output task directory already exists: {slug}")
            history = _normalize_history(spec["history"])
            task = _normalize_task(spec, len(history))
            gold = _normalize_judgment(spec["evidence"])
            instruction = redact_text(str(spec["instruction"])).strip()

            folder.mkdir(mode=0o755, parents=False, exist_ok=False)
            created = True
            _write_file_0644(folder / "instruction.md", instruction + "\n")
            _write_file_0644(
                folder / "task.json",
                json.dumps(task, indent=2, ensure_ascii=False) + "\n",
            )
            _write_file_0644(
                folder / "history.jsonl",
                "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in history),
            )
            _write_file_0644(
                folder / "judgment.json",
                json.dumps(gold, indent=2, ensure_ascii=False) + "\n",
            )

            _, loaded_task, loaded_history, loaded_gold = bench.load(slug, root=root)
            target = [e["seq"] for e in bench.evidence(loaded_gold)]
            bench.require(
                bench.score(loaded_history, target, loaded_gold)
                and not bench.score(loaded_history, [], loaded_gold),
                "reference or empty retrieval failed",
            )
            ranked = bench.baseline(loaded_history, loaded_task)
            for link in bench.evidence(loaded_gold):
                other = bench.removed(loaded_history, link)
                bench.require(
                    not bench.score(other, target, loaded_gold),
                    "removal still passes",
                )
                bench.require(
                    ranked == bench.baseline(other, loaded_task),
                    "removal changed literal matches",
                )

            diag = _diagnostics(loaded_task, loaded_history, loaded_gold)
            if enforce_long_gap_100 and diag["panel"] in {"long", "native"}:
                if diag["chain_windows"]["100"]:
                    raise ValueError(
                        f"{diag['panel']} panel violates chain_windows.100=false "
                        f"(earliest mark seq={min(target)}, events={len(loaded_history)})"
                    )
                if diag["tail_20"]:
                    raise ValueError(
                        f"{diag['panel']} panel leaks primary evidence in last 20 events"
                    )
            accepted.append({"slug": slug, "family": loaded_task["family"], **diag})
        except Exception as exc:
            if created and folder is not None and folder.exists():
                shutil.rmtree(folder)
            rejected.append({"slug": slug or "<unknown>", "reason": str(exc)})

    return {"accepted": accepted, "rejected": rejected}


def build_pack(
    tasks_dir: Path | str,
    groups_path: Path | str,
    out_dir: Path | str,
    *,
    overwrite: bool = False,
) -> dict:
    """Build a data-only external pack and verify it with private_pack.verify()."""
    src_tasks = Path(tasks_dir)
    src_groups = Path(groups_path)
    dest = Path(out_dir)
    if dest.resolve().is_relative_to(bench.ROOT):
        raise ValueError("external pack must be outside repository root")
    if dest.exists():
        if not overwrite:
            raise ValueError(f"pack destination already exists: {dest}")
        shutil.rmtree(dest)

    assignment = json.loads(
        src_groups.read_text(encoding="utf-8"), object_pairs_hook=bench.unique
    )
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    dest_tasks = dest / "tasks"
    dest_tasks.mkdir(mode=0o700, parents=False, exist_ok=False)
    _write_file_0644(
        dest / "groups.json",
        json.dumps(assignment, indent=2, ensure_ascii=False) + "\n",
    )

    for folder in sorted(src_tasks.iterdir()):
        if not folder.is_dir():
            continue
        if folder.is_symlink():
            raise ValueError(f"symlink task directory refused: {folder.name}")
        target_folder = dest_tasks / folder.name
        target_folder.mkdir(mode=0o700, parents=False, exist_ok=False)
        for name in sorted(bench.FILES):
            src_file = folder / name
            if src_file.is_symlink() or not src_file.is_file():
                raise ValueError(f"missing or invalid task file: {folder.name}/{name}")
            dst_file = target_folder / name
            shutil.copyfile(src_file, dst_file)
            os.chmod(dst_file, 0o644)

    rows, digest = private_pack.verify(dest)
    stages: dict[str, int] = {}
    for row in rows:
        stages[row["stage"]] = stages.get(row["stage"], 0) + 1
    return {
        "rows": rows,
        "sha256": digest,
        "tasks": len(rows),
        "families": len({r["family"] for r in rows}),
        "stages": stages,
    }


def _cmd_mine_commits(args: argparse.Namespace) -> int:
    results = mine_commits(
        args.repo,
        limit=args.limit,
        impl_prefix=args.impl_prefix,
        test_prefix=args.test_prefix,
        max_impl_files=args.max_impl_files,
        max_test_files=args.max_test_files,
        rev=args.rev,
    )
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


def _cmd_compile(args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    report = compile_spec(
        raw, args.out, enforce_long_gap_100=not args.allow_short_long_gap
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 1 if report["rejected"] and not report["accepted"] else 0


def _cmd_pack(args: argparse.Namespace) -> int:
    report = build_pack(
        args.tasks, args.groups, args.out, overwrite=args.overwrite
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    mine = sub.add_parser(
        "mine-commits", help="Mine single-parent impl+test commits from a Git repo"
    )
    mine.add_argument("--repo", required=True)
    mine.add_argument("--rev", default="HEAD")
    mine.add_argument("--limit", type=int, default=20)
    mine.add_argument("--impl-prefix", default="loopx")
    mine.add_argument("--test-prefix", default="tests")
    mine.add_argument("--max-impl-files", type=int, default=4)
    mine.add_argument("--max-test-files", type=int, default=4)
    mine.set_defaults(func=_cmd_mine_commits)

    comp = sub.add_parser(
        "compile", help="Compile JSON task spec(s) into bench-validated directories"
    )
    comp.add_argument("--spec", required=True)
    comp.add_argument("--out", required=True)
    comp.add_argument("--allow-short-long-gap", action="store_true")
    comp.set_defaults(func=_cmd_compile)

    pack = sub.add_parser(
        "pack", help="Build and verify a data-only external operator pack"
    )
    pack.add_argument("--tasks", required=True)
    pack.add_argument("--groups", required=True)
    pack.add_argument("--out", required=True)
    pack.add_argument("--overwrite", action="store_true")
    pack.set_defaults(func=_cmd_pack)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
