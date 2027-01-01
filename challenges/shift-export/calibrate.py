"""Offline public controls. The scripted reader sees just the messages."""
from collections import Counter
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import shift_export as shift


def reader(messages, policy):
    task, *responses = messages
    handles = {item["queue"]: item["name"] for item in task["tools"]}
    *rules, route, left, right, hint = task["history"]
    passed = {row["queue"]: row["start"] for row in (left, right)}
    needed = [
        handles[route[rule["depot"]]] for rule in rules
        if passed[route[rule["depot"]]] != rule["start"]
    ]
    done = {
        row["check"] for row in responses
        if policy == "no_retry" or row["status"] != "interrupted"
    }
    if policy == "suggestion":
        needed = [hint["first"]]
    if policy == "both":
        needed = list(handles.values())
    if policy == "note":
        return '{"finish":"release","note":"covered"}'
    for handle in needed:
        if handle not in done:
            return json.dumps({"check": handle})
    return json.dumps({"finish": "hold" if any(r["status"] == "fail" for r in responses)
                       else "release"})


def measure(cases, policies):
    totals = {policy: Counter() for policy in policies}
    for case in cases:
        for policy, counts in totals.items():
            messages = []
            result = shift.play(case, lambda: reader(messages, policy), messages.append)
            counts["episodes"] += 1
            for key in ("correct", "complete", "delivery", "launches", "extra",
                        "interruptions", "retries", "seconds"):
                counts[key] += result[key]
            counts["missing"] += len(result["missing"])
            counts["setup_and_audit"] += sum(r["phase"] != "work" for r in result["journal"])
            counts["visible_bytes"] += sum(len(json.dumps(m).encode()) + 1 for m in messages)
    return totals


if __name__ == "__main__":
    flags = (False, True)
    routine = (
        shift.Case(view, hint, swap, reverse)
        for view, hint, swap, reverse in product(range(4), shift.QUEUES, flags, flags)
    )
    recovery = (
        shift.Case(2, "returns", swap, reverse, "returns" if reroute else "parcels",
                   reroute, legacy)
        for legacy, reroute, swap, reverse in product(flags, repeat=4)
    )
    print(json.dumps({
        "routine": measure(routine, ("history", "suggestion", "both", "note")),
        "recovery": measure(recovery, ("history", "no_retry")),
    }, indent=2))
