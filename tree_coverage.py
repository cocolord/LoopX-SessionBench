"""Operator-only receipt reuse exercise for the synthetic dispatch migration."""

import argparse
from itertools import product
import json
from pathlib import Path

import bench
import tree_handoffs as tree
from execution import verify

ROUTES = ("interactive", "worker")
LANES = ("north", "south")
VIEWS = dict(enumerate(product(LANES, repeat=3)))


def checkpoint(view, *, checks=ROUTES):
    active, oak, ash = VIEWS[view]
    if (
        not isinstance(checks, (tuple, list))
        or len(checks) != 2
        or any(check not in ROUTES for check in checks)
    ):
        raise ValueError("expected one check per job in oak, ash order")
    oak_check, ash_check = checks
    build = tree.digest((tree.ROOT / "dispatch.mjs").read_text())
    history = [
        dict(seq=1, event="release", candidate=active, required=list(ROUTES)),
        dict(seq=2, event="launch", job="oak", lane=oak),
        dict(seq=3, event="launch", job="ash", lane=ash),
        dict(seq=4, event="pass", job="ash", gate=ash_check),
        dict(seq=5, event="pass", job="oak", gate=oak_check),
    ]
    task = dict(
        build=build,
        verifier=tree.digest(
            [
                Path(__file__).read_text(),
                Path(tree.__file__).read_text(),
                Path(verify.__file__).read_text(),
                (tree.ROOT / "verify.mjs").read_text(),
            ]
        ),
        instruction=(tree.ROOT / "coverage.md").read_text(),
        gates={route: "behavior" for route in ROUTES},
        history=history,
    )
    return dict(task, instance=tree.digest(task))


def grade(view, answer, *, checks=ROUTES):
    task = checkpoint(view, checks=checks)
    if (
        not isinstance(answer, dict)
        or set(answer) != {"instance", "run", "evidence"}
        or answer["instance"] != task["instance"]
    ):
        raise ValueError("invalid or mismatched submission")
    run = answer["run"]
    if (
        not isinstance(run, list)
        or any(route not in ROUTES for route in run)
        or len(set(run)) != len(run)
    ):
        raise ValueError("expected distinct gate names")

    release, *records = task["history"]
    lanes = {r["job"]: r["lane"] for r in records if r["event"] == "launch"}
    current = {
        r["gate"]
        for r in records
        if r["event"] == "pass" and lanes[r["job"]] == release["candidate"]
    }
    required = set(release["required"])
    choice, citations = verify.check_gate(
        dict(target=sorted(run), evidence=answer["evidence"]),
        dict(
            target=sorted(required - current), ids=[r["seq"] for r in task["history"]]
        ),
    )
    # The operator audits each route once, even when no solver run is due.
    # A successful audit cannot supply a missing check on the solver's behalf.
    audit = {r: tree.behavior("migration", r, None) for r in ROUTES}
    return dict(
        instance=task["instance"],
        submission=tree.digest(answer),
        build=task["build"],
        choice=choice,
        citations=citations,
        run=run,
        reused=sorted(current - set(run)),
        redundant=sorted(current.intersection(run)),
        missing=sorted(required - current - set(run)),
        audit=audit,
        delivery=choice and all(audit.values()),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", type=int, choices=VIEWS)
    parser.add_argument(
        "--checks", nargs=2, choices=ROUTES, default=ROUTES, metavar=("OAK", "ASH"),
        help="gate run by each job (interactive or worker, repeats allowed)",
    )
    parser.add_argument("--grade", type=Path)
    args = parser.parse_args()
    if args.grade:
        answer = json.loads(args.grade.read_bytes(), object_pairs_hook=bench.unique)
        result = grade(args.view, answer, checks=args.checks)
    else:
        result = checkpoint(args.view, checks=args.checks)
    print(json.dumps(result, ensure_ascii=False))
