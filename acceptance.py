"""Score a frozen product on the public executable panel, outside the solver."""

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import mean
import subprocess

import autonomous
import bench
import executable
import native


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=bench.unique)


def frozen(run):
    """Require the version accepted by the operator, not a mutable work file."""
    digest = hashlib.sha256(
        autonomous.snapshot(run / "final/submission.mjs")
    ).hexdigest()
    receipt = load(run / "final/results.json")
    if receipt["stage"] != "final" or receipt["sha256"] != digest:
        raise ValueError("changed final")
    if (run / "started.json").exists():
        meta = load(run / "started.json")
        events = [
            json.loads(line, object_pairs_hook=bench.unique)
            for line in (run / "events.jsonl").read_text().splitlines()
        ]
        if [e["sha256"] for e in events if e["event"] == "final"] != [
            digest
        ] or hashlib.sha256(
            autonomous.snapshot(run / "final.mjs")
        ).hexdigest() != digest:
            raise ValueError("unbound final")
        if meta["settings"].get("fixed_window"):
            saves = [e for e in events if e["event"] == "candidate"]
            if (
                not saves
                or saves[-1]["sha256"] != digest
                or not 0 <= saves[-1]["elapsed"] < meta["seconds"]
            ):
                raise ValueError("expected last timely save")
    return digest


def panel(exports):
    """Bind each public pair to the two histories and keys pinned by executable.py."""
    for family, case in executable.CASES.items():
        views, ids = executable.views(case)
        expected = dict(views)
        tasks = sorted((exports / family).glob("*/instruction.md"))
        if len(tasks) != 2 or tasks[0].read_bytes() != tasks[1].read_bytes():
            raise ValueError("expected two identical handoffs")
        for instruction in tasks:
            task = instruction.parent
            key = load(task / "tests/key.json")
            if (
                key.get("policy") != family
                or not instruction.read_text().startswith(case.brief + "\n")
                or (task / "tests/verify.py").read_bytes()
                != (executable.KIT / "verify.py").read_bytes()
            ):
                raise ValueError("stale execution policy, regenerate both exports")
            history = (task / "environment/history.jsonl").read_text().splitlines()
            if key["ids"] != ids or expected.pop(key["target"], None) != list(
                map(json.loads, history)
            ):
                raise ValueError("unmatched history or action")
            yield family, task.name, native.view_digest(task)


def outcome(row):
    if (
        type(row["calls"]) is not int
        or not 0 <= row["calls"] <= 40
        or type(row["seconds"]) not in (int, float)
        or not math.isfinite(row["seconds"])
        or row["seconds"] < 0
    ):
        raise ValueError("invalid budget receipt")
    if row.get("invalid") is True and row["full"] is False:
        if any(row.get(k) for k in ("common", "regression", "canary", "evidence")):
            raise ValueError("contradictory invalid submission")
        return False, False
    sealed = row["sealed_at"]
    if type(sealed) not in (int, float) or not (
        0 <= sealed <= row["seconds"] and sealed < 600
    ):
        raise ValueError("unverified submission time")
    if any(type(row[k]) is not bool for k in ("regression", "canary", "evidence")):
        raise ValueError("expected boolean checks")
    common = row["regression"] and row["canary"]
    strict = common and row["evidence"]
    if row["common"] is not common or row["full"] is not strict:
        raise ValueError("contradictory checks")
    return common, strict


def score(rows, digest):
    """One independent pair per family in this edition, each with equal weight."""
    families = {}
    arms = set()
    seen = set()
    ready = True
    for family, view, row in rows:
        arms.add(row["arm"])
        if row["arm"] not in ("candidate", "augmented") or row["sha256"] != digest:
            raise ValueError("wrong product")
        if row["view"] != view or view in seen:
            raise ValueError("missing or duplicated view")
        seen.add(view)
        common, strict = outcome(row)
        if type(row["interface_ok"]) is not bool:
            raise ValueError("missing interface check")
        ready &= row["interface_ok"]
        families.setdefault(family, []).append((common, strict, row["seconds"]))
    if len(arms) != 1 or any(len(pair) != 2 for pair in families.values()):
        raise ValueError("one access policy and complete pairs required")
    results = {
        f: dict(success=all(r[0] for r in pair), strict=all(r[1] for r in pair))
        for f, pair in families.items()
    }
    values = dict(
        paired_success=mean(int(r["success"]) for r in results.values()),
        paired_strict=mean(int(r["strict"]) for r in results.values()),
        solver_seconds=mean(r[2] for pair in families.values() for r in pair),
    )
    spec = load(Path(__file__).with_name("acceptance.json"))
    candidate = "sha256:" + digest
    # Public tasks have already been exposed. Leave the independent confirmation
    # gate unverified even at 100%. Only LoopX owns ratchet state and promotion.
    observation = dict(
        candidate_ref=candidate,
        gate_results=[
            dict(gate_id="gate.panel", passed=True),
            dict(gate_id="gate.interface", passed=ready),
        ],
        metric_readings=[
            dict(metric_id=m["id"], candidate_ref=candidate, value=values[m["metric"]])
            for m in spec["metrics"]
        ],
    )
    return dict(
        scope="public_rehearsal",
        arm=arms.pop(),
        interface_ok=ready,
        families=results,
        **values,
        bootstrap=spec,
        observation=observation,
    )


def evaluate(exports, receipts, run, loopx=None):
    entries = list(panel(exports))
    expected = {receipts / family / name / "result" for family, name, _ in entries}
    if set(receipts.glob("*/*/result")) != expected:
        raise ValueError("expected one receipt for every preassigned view")
    report = score(
        [
            (family, view, load(receipts / family / name / "result"))
            for family, name, view in entries
        ],
        frozen(run),
    )
    if loopx:
        owner = (loopx / "loopx/control_plane/goals/acceptance_tree.ts").resolve()
        script = """
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const { bootstrapAcceptanceTree, evaluateAcceptanceTree } = await import(pathToFileURL(process.argv[1]));
const { bootstrap, observation } = JSON.parse(readFileSync(0, 'utf8'));
const tree = bootstrapAcceptanceTree({goal_id: 'sessionbench', ...bootstrap});
console.log(JSON.stringify(evaluateAcceptanceTree(tree, observation)));
"""
        report["tree"] = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "--experimental-transform-types",
                    "--input-type=module",
                    "-e",
                    script,
                    str(owner),
                ],
                input=json.dumps(report).encode(),
                timeout=30,
            )
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("exports", "receipts", "run"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--loopx",
        type=Path,
        help="Trusted LoopX checkout for in-memory AcceptanceTree evaluation",
    )
    print(json.dumps(evaluate(**vars(parser.parse_args())), indent=2))
