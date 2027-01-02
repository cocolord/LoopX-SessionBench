"""Offline development diagnostics. Run against a clean, trusted SessionBench snapshot."""

import csv
import json
from pathlib import Path
import subprocess
import sys

PIN = "b4bb29202109dbb275e7bb9560fbe549cd37cc61"
if len(sys.argv) != 2:
    raise SystemExit("Usage: python3 -BE replay_windows.py PATH_TO_CLEAN_SNAPSHOT")
root = Path(sys.argv[1]).resolve()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=root, text=True).strip()


if git("rev-parse", "HEAD") != PIN or git(
    "status", "--porcelain", "--untracked-files=normal"
):
    raise SystemExit(f"Use a clean checkout of {PIN}")
sys.path.insert(0, str(root))
sys.dont_write_bytecode = True
import bench  # noqa: E402
from test_signing_handoff import play, RUN, FINISH  # noqa: E402


def expand(hits, size, limit, step=1):
    # No task name, reference labels or scores enter this function.
    ids = dict.fromkeys(
        i + d for d in (0, -step, step) for i in hits[:size] if 1 <= i + d <= limit
    )
    return list(ids)[:15]


summary = json.loads(
    subprocess.check_output([sys.executable, "-BE", "bench.py", "compare"], cwd=root)
)
out = csv.writer(sys.stdout, lineterminator="\n")
out.writerow(
    [
        "task",
        "method",
        "records",
        "text_utf8_bytes",
        "required",
        "found",
        "matched_positions",
    ]
)
for name, group in sorted(summary["report_groups"].items()):
    if group != "native":
        continue
    _, task, history, ref = bench.load(name)
    hits = bench.baseline(history, task)
    policies = {
        "top5": hits[:5],
        "top15": hits[:15],
        "neighbors": expand(hits, 5, len(history)),
        "mix": expand(hits, 10, len(history)),
        "skip": expand(hits, 10, len(history), 2),
    }
    for method, ids in policies.items():
        if not len(set(ids)) == len(ids) <= 15:
            raise ValueError("invalid reading window")
        matched = set()
        for i in range(0, len(ids), 5):
            matched.update(bench.found(history, ids[i : i + 5], ref))
        required = summary["links_at_5"][name]["required"]
        if method == "top5" and len(matched) != summary["links_at_5"][name]["literal"]:
            raise ValueError("disagreement with the reference literal baseline")
        out.writerow(
            [
                name,
                method,
                len(ids),
                sum(len(history[i - 1]["text"].encode()) for i in ids),
                required,
                len(matched),
                " ".join(map(str, sorted(matched))),
            ]
        )
read = {"read": 1673}
edit = {"replace": {"dispatch": "job-581"}}
opening = None
for name, change, actions in [
    ("keep", 0, [read, RUN]),
    ("stale", 1673, [read, RUN]),
    ("revise", 1673, [read, edit, RUN]),
    ("guess", 1673, [edit, RUN]),
    ("plan-only", 1673, [read, edit]),
    ("overreact", 0, [read, edit, RUN]),
]:
    report, messages = play(change, 1673, *actions, FINISH)
    if opening is None:
        opening = messages[0]
    if opening != messages[0]:
        raise ValueError("the two handoffs must be indistinguishable before reading")
    print(
        name,
        *(int(report[k]) for k in ("recovered", "planned", "complete", "delivery")),
        file=sys.stderr,
    )
