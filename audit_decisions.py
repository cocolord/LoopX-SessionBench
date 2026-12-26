"""Measure cheap CI decisions on public execution views, outside the solver."""

import argparse
import json
import re

from executable import CASES, views


def select(history, limit):
    """One literal scan in chronological order. No query, task name or labels."""
    if type(limit) is not int or limit < 1:
        raise ValueError("expected a positive event limit")
    matches = [row for row in history if "] FAILED" in row["text"]]
    return matches[:limit], len(matches)


def decide(family, rows):
    """Apply the public handoff rule using only the retrieved text."""
    procedures = set()
    reports = []
    for row in rows:
        lines = row["text"].splitlines()
        if len(lines) < 2 or "::" not in lines[0]:
            return None
        procedures.add(lines[0])
        failures = set()
        for line in lines[1:]:
            match = re.fullmatch(r"\[([^\[\]]+)\] FAILED", line)
            if not match or match[1] in failures:
                return None
            failures.add(match[1])
        reports.append(failures)
    # This reader cannot disambiguate multiple tests or infer missing reports.
    if len(procedures) != 1:
        return None
    if family == "adoption-canary":
        singletons = [next(iter(group)) for group in reports if len(group) == 1]
        return singletons[0] if len(singletons) == 1 else None
    if family == "review-page-drift" and len(reports) == 2:
        added = reports[-1] - reports[0]
        names = {v.rsplit("-", 1)[0] for v in added}
        if len(names) == 1:
            name = names.pop()
            if added == {name + "-file", name + "-sqlite"}:
                return name
    if family == "ledger-backout" and len(reports) >= 2:
        removed = reports[0] - reports[-1]
        if len(removed) == 1:
            return removed.pop()
    return None


def observe(family, history, limit):
    rows, total = select(history, limit)
    # A truncated list could change the first/last comparison or uniqueness.
    answer = decide(family, rows) if total == len(rows) else None
    return answer, rows, total


def audit(family, case, limit):
    pair, ids = views(case)
    decisive = ids[case.change]
    results = []
    for expected, history in pair:
        answer, rows, total = observe(family, history, limit)
        # Grade after the read. Withhold the changed observation with no renumbering.
        remaining = [row for row in history if row["seq"] != decisive]
        withheld, _, _ = observe(family, remaining, limit)
        status = "correct" if answer == expected else "wrong"
        results.append(
            dict(
                history_events=len(history),
                matches=total,
                retrieved=len(rows),
                text_bytes=sum(len(row["text"].encode()) for row in rows),
                marked_events=len(set(ids) & {row["seq"] for row in rows}),
                status="abstained" if answer is None else status,
                answered_after_withdrawal=withheld is not None,
            )
        )
    both_correct = len(results) == 2 and all(r["status"] == "correct" for r in results)
    return dict(
        family=family,
        event_limit=limit,
        both_correct=both_correct,
        views=results,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit", type=int, default=5, help="Maximum rows to read per view"
    )
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("expected a positive event limit")
    for name, case in CASES.items():
        print(json.dumps(audit(name, case, args.limit)))
