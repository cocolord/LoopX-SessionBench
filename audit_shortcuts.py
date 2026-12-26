"""Author-side paired position and formatting probes. No solver or grading inputs."""

import argparse
from collections import Counter
import json
from pathlib import Path

import bench
from metrics import shortcut_rankings


def json_container(text):
    """Recognize whole tool records without inspecting keys or matching a task."""
    if not text.lstrip().startswith(("{", "[")):
        return False
    try:
        return isinstance(json.loads(text), (dict, list))
    except (ValueError, RecursionError):
        return False


def select(prefix, budget):
    positions = shortcut_rankings(prefix, budget)
    center = len(prefix) // 2
    # Grow the centered window one event at a time, starting on the left.
    positions["middle"] = []
    for i in range(min(len(prefix), budget)):
        offset = i // 2 if i % 2 == 0 else -(i // 2 + 1)
        positions["middle"].append(prefix[center + offset]["seq"])
    tools = [r for r in prefix if r["kind"] == "tool_result"]
    positions["first_tools"] = [r["seq"] for r in tools[:budget]]
    positions["last_tools"] = [r["seq"] for r in reversed(tools[-budget:])]
    # A short stream of machine receipts can stand out among source excerpts.
    records = [r["seq"] for r in tools if json_container(r["text"])]
    positions["json_containers"] = records[:budget]
    positions["recent_json_containers"] = records[::-1][:budget]
    counts = Counter(r["text"][:8] for r in tools)
    rare = sorted(tools, key=lambda r: counts[r["text"][:8]])
    positions["rare_prefix"] = [r["seq"] for r in rare[:budget]]
    return positions


def thresholds(rankings, needed):
    """Smallest extra budget exposing every required slot for each selector."""
    hits = {}
    for key, ids in rankings.items():
        ranks = {seq: rank for rank, seq in enumerate(ids, 1) if seq in needed}
        if ranks and len(ranks) == len(needed):
            hits[key] = max(ranks.values())
    return hits


def audit(history, gold, *, budget=5, tail=0, sweep=False):
    """Compare slot availability, including the replacement at the same position."""
    bench.require(type(budget) is int and budget > 0, "expected a positive budget")
    bench.require(type(tail) is int and tail >= 0, "expected a nonnegative tail")
    end = max(0, len(history) - tail)
    marks = bench.evidence(gold)
    needed = {m["seq"] for m in marks if m["seq"] <= end}
    original = select(history[:end], budget)
    covered = thresholds(original, needed)
    stable = dict(covered)
    controls = []
    for hop, mark in enumerate(marks, 1):
        target = mark["seq"]
        changed = (
            original
            if target > end
            else select(bench.removed(history[:end], mark), budget)
        )
        hits = thresholds(changed, needed)
        stable = {k: max(stable[k], hits[k]) for k in stable if k in hits}
        control = dict(
            hop=hop,
            in_tail=target > end,
            control_complete=list(hits),
            gained=[
                key
                for key, ids in changed.items()
                if target in ids and target not in original[key]
            ],
            lost=[
                key
                for key, ids in changed.items()
                if target not in ids and target in original[key]
            ],
        )
        if sweep:
            control["first_budget"] = hits
        controls.append(control)
    result = dict(
        budget=budget,
        tail_events=len(history) - end,
        tail_only=not needed,
        required=len(marks),
        original_complete=list(covered),
        controls=controls,
    )
    if sweep:
        result.update(original_first_budget=covered, all_views_first_budget=stable)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?")
    parser.add_argument("--tasks-root", type=Path, default=bench.TASKS)
    parser.add_argument("--budget", type=int, default=5)
    parser.add_argument("--tail-events", type=int, default=0)
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="report first full coverage for each selector through --budget",
    )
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
            result = audit(
                history,
                gold,
                budget=args.budget,
                tail=args.tail_events,
                sweep=args.sweep,
            )
            if args.sweep:
                result["family"] = task["family"]
            print(json.dumps(dict(task=name, panel=bench.panel(task), **result)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
