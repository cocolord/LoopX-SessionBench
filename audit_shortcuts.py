"""Author-side paired position and formatting probes. No solver or grading inputs."""

import argparse
from collections import Counter
import json
from pathlib import Path

import bench
from metrics import shortcut_positions


def select(prefix, budget):
    positions = shortcut_positions(prefix, budget)
    start = max(0, len(prefix) // 2 - budget // 2)
    positions["middle"] = {r["seq"] for r in prefix[start : start + budget]}
    tools = [r for r in prefix if r["kind"] == "tool_result"]
    positions["first_tools"] = {r["seq"] for r in tools[:budget]}
    positions["last_tools"] = {r["seq"] for r in tools[-budget:]}
    counts = Counter(r["text"][:8] for r in tools)
    rare = sorted(tools, key=lambda r: counts[r["text"][:8]])
    positions["rare_prefix"] = {r["seq"] for r in rare[:budget]}
    return positions


def audit(history, gold, *, budget=5, tail=0):
    """Compare slot availability, including the replacement at the same position."""
    bench.require(type(budget) is int and budget > 0, "expected a positive budget")
    bench.require(type(tail) is int and tail >= 0, "expected a nonnegative tail")
    end = max(0, len(history) - tail)
    marks = bench.evidence(gold)
    needed = {m["seq"] for m in marks if m["seq"] <= end}
    original = select(history[:end], budget)
    covered = [key for key, ids in original.items() if needed <= ids] if needed else []
    controls = []
    for hop, mark in enumerate(marks, 1):
        target = mark["seq"]
        if target > end:
            controls.append(
                dict(
                    hop=hop, in_tail=True, control_complete=covered, gained=[], lost=[]
                )
            )
            continue
        changed = select(bench.removed(history[:end], mark), budget)
        controls.append(
            dict(
                hop=hop,
                in_tail=False,
                control_complete=[key for key, ids in changed.items() if needed <= ids],
                gained=[
                    key for key, ids in changed.items() if target in ids - original[key]
                ],
                lost=[
                    key for key, ids in changed.items() if target in original[key] - ids
                ],
            )
        )
    return dict(
        budget=budget,
        tail_events=len(history) - end,
        tail_only=not needed,
        required=len(marks),
        original_complete=covered,
        controls=controls,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?")
    parser.add_argument("--tasks-root", type=Path, default=bench.TASKS)
    parser.add_argument("--budget", type=int, default=5)
    parser.add_argument("--tail-events", type=int, default=0)
    args = parser.parse_args()
    try:
        root = args.tasks_root
        bench.require(
            root.is_dir() and not root.is_symlink(), "expected a tasks directory"
        )
        names = [args.task] if args.task else sorted(p.name for p in root.iterdir())
        bench.require(names, "no tasks")
        for name in names:
            _, task, history, gold = bench.load(name, root=root)
            result = audit(history, gold, budget=args.budget, tail=args.tail_events)
            print(json.dumps(dict(task=name, panel=bench.panel(task), **result)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
