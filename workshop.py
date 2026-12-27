"""Evaluate a reviewed retrieval policy through the LoopX Workbench API."""

import argparse
import json
from pathlib import Path
import re
import subprocess
import time

import bench
import native

ROOT = Path(__file__).resolve().parent / "workshop"
IMAGE = "node:24.21.0-bookworm"


def install_policy(name, policy):
    for src, filename in [(ROOT / "run.mjs", "run.mjs"), (policy, "policy.mjs")]:
        if not src.is_file() or src.is_symlink():
            raise ValueError("expected a regular, reviewed module")
        native.docker("cp", src, name + ":/srv/" + filename)
    native.docker("exec", name, "chmod", "644", "/srv/run.mjs", "/srv/policy.mjs")
    return (
        native.docker("exec", name, "sha256sum", "/srv/policy.mjs").decode().split()[0]
    )


def measure(history, gold, result):
    pool = result.get("pool")
    if (
        not isinstance(pool, list)
        or any(
            not isinstance(k, str)
            or not re.fullmatch(r"e[1-9][0-9]*", k)
            or int(k[1:]) > len(history)
            for k in pool
        )
        or len(set(pool)) != len(pool)
    ):
        raise ValueError("invalid pool")
    calls = result.get("searches")
    if type(calls) is not int or not 1 <= calls <= 4 or len(pool) > 10 * calls:
        raise ValueError("invalid search budget")
    hits = result.get("hits")
    if not isinstance(hits, list) or any(
        not isinstance(h, dict) or h.get("turn_id") not in pool for h in hits
    ):
        raise ValueError("unseen turn")
    ids = [int(hit["turn_id"][1:]) for hit in hits]
    seen = bench.found(history, ids, gold)
    required = {m["seq"] for m in bench.evidence(gold)}
    return dict(
        links=len(seen),
        required=len(required),
        complete=len(seen) == len(required),
        available=sum(f"e{i}" in pool for i in required),
        calls=calls,
    )


def trial(slug, checkout, policy):
    name = None
    row = {}
    stage = "task"
    try:
        _, task, history, gold = bench.load(slug)
        row["panel"] = bench.panel(task)
        stage = "container"
        name = (
            native.docker(
                "run",
                "-d",
                "--pull=never",
                "--network=none",
                "--memory=2g",
                "--cpus=2",
                "--pids-limit=128",
                "--security-opt=no-new-privileges",
                "-e",
                "HOME=/tmp",
                IMAGE,
                "sleep",
                "240",
            )
            .decode()
            .strip()
        )
        stage = "provider"
        native.install(name, "sess", history, checkout)
        stage = "policy"
        row["policy"] = install_policy(name, policy)
        stage = "execute"
        start = time.monotonic()
        response = native.docker(
            "exec",
            "-u",
            "1000:1000",
            name,
            "node",
            "/srv/run.mjs",
            task["query"],
            timeout=30,
        )
        duration = time.monotonic() - start
        stage = "response"
        result = json.loads(response)
        if not isinstance(result, dict):
            raise ValueError("missing runner output")
        receipts = result.get("receipts")
        if (
            not isinstance(receipts, list)
            or len(receipts) != result.get("searches")
            or any(
                not isinstance(r, dict) or not isinstance(r.get("coverage_state"), str)
                for r in receipts
            )
        ):
            raise ValueError("missing search receipts")
        return dict(
            **row,
            status="ok",
            receipts=receipts,
            seconds=round(duration, 3),
            **measure(history, gold, result),
        )
    except (OSError, subprocess.SubprocessError, RuntimeError, ValueError):
        # Never publish provider stderr or turn a failed trial into zero recall.
        return dict(**row, status="error", stage=stage)
    finally:
        if name:
            native.docker("rm", "-f", name)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--loopx", required=True, type=Path)
    p.add_argument("--policy", type=Path, required=True)
    p.add_argument("tasks", nargs="+")
    args = p.parse_args(argv)

    def revision():
        return subprocess.check_output(
            ["git", "-C", args.loopx, "rev-parse", "HEAD"], text=True
        ).strip()

    pinned = revision()
    failed = False
    for slug in args.tasks:
        bench.location(slug)  # Only echo well-formed task names.
        pair = []
        for arm, policy in (
            ("starter", ROOT / "starter.mjs"),
            ("candidate", args.policy),
        ):
            if revision() != pinned:
                raise ValueError("LoopX checkout changed during comparison")
            start = time.monotonic()
            row = trial(slug, args.loopx, policy)
            pair.append(
                dict(arm=arm, elapsed_seconds=round(time.monotonic() - start, 3), **row)
            )
            if arm == "starter" and row.get("stage") in (
                "task",
                "container",
                "provider",
            ):
                pair.append(dict(arm="candidate", status="not_run", stage=row["stage"]))
                break
        if revision() != pinned:
            raise ValueError("LoopX checkout changed during comparison")
        valid = all(r["status"] == "ok" for r in pair)
        failed |= not valid
        for row in pair:
            print(
                json.dumps(dict(loopx=pinned, task=slug, pair_valid=valid, **row)),
                flush=True,
            )
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
