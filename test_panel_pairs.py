"""Fixture-specific release checks. These never serve as a retriever or scorer."""

import re
import unittest

import bench


class Incomplete(Exception):
    pass


def read(history, prefix, pattern):
    rows = [r["text"] for r in history if r["text"].startswith(prefix)]
    if len(rows) != 1 or not (match := re.search(pattern, rows[0])):
        raise Incomplete(prefix)
    return match.groups()


def signing(history):
    (wave,) = read(
        history,
        "merge train | signed release cut 18 | SDK-418 rc7 production mac-arm",
        r"assigned to wave (orbit-\d+)",
    )
    (job,) = read(
        history,
        f"fanout commit | {wave} | production generation 3 |",
        r"mac-arm retained (job-\d+)",
    )
    (receipt,) = read(
        history,
        f"broker export | production | {job} | closing fence C8.",
        r"Accepted before split at offset \d+ under receipt (RC-\d+)\. No cancel, expiry, completion, replacement or later submission through C8",
    )
    abi, option = read(
        [r for r in history if r["text"].endswith("Pin frozen through C8.")],
        f"release pin export | {wave} production | ABI ",
        r"ABI (\d+) options .*controller countersigned (\w+) for this wave",
    )
    keep, revoke = read(
        history,
        f"signed behavior matrix | release ABI {abi} |",
        r"(\w+) carries an accepted remaining key .*?\. (\w+) invalidates it at the split",
    )
    return {keep: "Reconcile", revoke: "Dispatch"}[option], job, receipt


def rollout(history):
    left, right, spec = read(
        history,
        "rollout board / QX-279 r17 / routing / signed pair selection |",
        r"B=(\w+) \+ (\w+) \| activated B \| comparison spec (\w+)",
    )
    (rule,) = read(
        history,
        f"spec registry / {spec} / effective r16 onward |",
        r"smaller final token increment .*Sampling: last observed (strictly below|at or below) the cap",
    )
    start = read(
        history,
        f"grader / accepted baseline / {left} and {right} / production\n",
        rf"{left}=(\d+)/(\d+), {right}=(\d+)/(\d+)",
    )
    runs = {}
    for name, meter, passes in ((left, *start[:2]), (right, *start[2:])):
        (samples,) = read(
            history,
            f"production journal | {name} | sealed |",
            r"\n((?:\d+/\d+, )+final \d+/\d+)\.",
        )
        points = [(int(x), int(y)) for x, y in re.findall(r"(\d+)/(\d+)", samples)]
        meters = [int(meter)] + [x for x, _ in points]
        if meters != sorted(set(meters)):
            raise ValueError("unordered checkpoint")
        runs[name] = [(x - int(meter), y - int(passes)) for x, y in points]
    cap = min(run[-1][0] for run in runs.values())
    gains = {
        name: [y for x, y in run if x < cap or (x == cap and rule == "at or below")][-1]
        for name, run in runs.items()
    }
    return max(gains, key=gains.get), cap, gains[left], gains[right]


class PairedDecisions(unittest.TestCase):
    def test_isolated_histories_and_material_reversals(self):
        for name, solve, expected, edit, flipped in [
            (
                "residual-signing-core",
                signing,
                ("Dispatch", "job-826", "RC-54"),
                (5, "countersigned F9", "countersigned K2"),
                ("Reconcile", "job-826", "RC-54"),
            ),
            (
                "residual-signing-long",
                signing,
                ("Reconcile", "job-581", "RC-88"),
                (5, "countersigned K2", "countersigned F9"),
                ("Dispatch", "job-581", "RC-88"),
            ),
            (
                "retrieval-rollout-core",
                rollout,
                ("lake14", 97, 20, 22),
                (5, "215/56", "217/56"),
                ("mesa37", 97, 20, 19),
            ),
            (
                "retrieval-rollout-long",
                rollout,
                ("vale81", 97, 23, 22),
                (5, "211/65", "210/65"),
                ("peak53", 97, 23, 31),
            ),
        ]:
            with self.subTest(name=name):
                _, _, history, gold = bench.load(name)
                marks = bench.evidence(gold)
                self.assertEqual(len(marks), 5)
                self.assertEqual(solve(history), expected)
                self.assertIn(expected[0], gold["accept"].split(".")[0])
                self.assertEqual(
                    solve([history[m["seq"] - 1] for m in marks]), expected
                )
                with self.assertRaises(Incomplete):
                    solve(history[-20:])
                for mark in marks:
                    with self.assertRaises(Incomplete):
                        solve(bench.removed(history, mark))
                    with self.assertRaises(Incomplete):
                        solve([*history, history[mark["seq"] - 1]])
                hop, old, new = edit
                mark = marks[hop - 1]
                text = history[mark["seq"] - 1]["text"]
                self.assertEqual(text.count(old), 1)
                changed = bench.removed(
                    history, dict(seq=mark["seq"], control_text=text.replace(old, new))
                )
                self.assertEqual(solve(changed), flipped)

    def test_same_request_without_copying_events(self):
        for family in ("residual-signing", "retrieval-rollout"):
            ask, task, core, _ = bench.load(family + "-core")
            request, other, long, _ = bench.load(family + "-long")
            self.assertEqual(ask, request)
            self.assertEqual(task["family"], other["family"])
            self.assertTrue(
                {r["text"] for r in core}.isdisjoint(r["text"] for r in long)
            )
