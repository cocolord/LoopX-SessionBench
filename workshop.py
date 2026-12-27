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
    pool = result["pool"]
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
    calls = result["searches"]
    if type(calls) is not int or not 1 <= calls <= 4 or len(pool) > 10 * calls:
        raise ValueError("invalid search budget")
    if any(h["turn_id"] not in pool for h in result["hits"]):
        raise ValueError("unseen turn")
    ids = [int(hit["turn_id"][1:]) for hit in result["hits"]]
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
    _, task, history, gold = bench.load(slug)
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
    try:
        native.install(name, "sess", history, checkout)
        digest = install_policy(name, policy)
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
        result = json.loads(response)
        return dict(
            task=slug,
            receipts=result["receipts"],
            panel=bench.panel(task),
            policy=digest,
            seconds=round(duration, 3),
            **measure(history, gold, result),
        )
    finally:
        native.docker("rm", "-f", name)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--loopx", required=True, type=Path)
    p.add_argument("--policy", type=Path, required=True)
    p.add_argument("tasks", nargs="+")
    args = p.parse_args()

    def revision():
        return subprocess.check_output(
            ["git", "-C", args.loopx, "rev-parse", "HEAD"], text=True
        ).strip()

    pinned = revision()
    for slug in args.tasks:
        pair = [
            trial(slug, args.loopx, policy)
            for policy in (ROOT / "starter.mjs", args.policy)
        ]
        if revision() != pinned:
            raise ValueError("LoopX checkout changed during comparison")
        for row in pair:
            print(json.dumps(dict(loopx=pinned, **row)), flush=True)
