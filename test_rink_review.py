"""Fixture diagnostics only. The solver sees no checkout, rubrics or branch table."""

import itertools
import re
import unittest
from datetime import time

import bench


def read_one(rows, pattern):
    values = [
        match.groups()
        for row in rows
        if row["kind"] == "tool_result" and (match := re.match(pattern, row["text"]))
    ]
    if len(values) != 1:
        raise ValueError(pattern)
    return values[0]


def decide(rows):
    (worker,) = read_one(
        rows, r"Duty verdict \| Release 41 emergency retry\. Signed report from (\w+)\."
    )
    first, tag, second, other = read_one(
        rows,
        r"Duty checkout \| emergency retry\. Worker (\w+) mounted ([\w-]+)\. "
        r"Worker (\w+) mounted ([\w-]+)\. Both pins verified\.",
    )
    if first == second or {tag, other} != {"rel-41", "rel-41-fix1"}:
        raise ValueError("ambiguous or missing checkout")
    pins = {first: tag, second: other}
    if worker not in pins:
        raise ValueError("no matching worker")
    if pins[worker] == "rel-41-fix1":
        return "repair"
    (due,) = read_one(
        rows, r"Emergency card \| Release 41\. Fleet seal due by (\d\d:\d\d)\. Signed"
    )
    (sealed,) = read_one(
        rows,
        r"Fleet receipt \| Release 41\. Monitor sealed nine healthy rinks at (\d\d:\d\d)\. Initial rollout complete\.",
    )
    return (
        "review"
        if time.fromisoformat(sealed) <= time.fromisoformat(due)
        else "rollback"
    )


class RinkReview(unittest.TestCase):
    def setUp(self):
        _, _, self.rows, key = bench.load("rink-release")
        self.marks = bench.evidence(key)
        marked = {link["seq"] for link in self.marks}
        self.support = [row for row in self.rows if row["seq"] in marked]

    def test_scope_and_missing_inputs(self):
        self.assertEqual(len({r["session"] for r in self.support}), 4)
        for view in (self.rows, self.support, self.rows[::-1]):
            self.assertEqual(decide(view), "review")
        for view in ([], self.rows[-20:], self.rows[-100:]):
            with self.assertRaises(ValueError):
                decide(view)
        for mark, action in zip(
            self.marks, ("repair", "rollback", "rollback", "repair"), strict=True
        ):
            seq = mark["seq"]
            with self.subTest(seq=seq):
                changed = bench.removed(self.rows, mark)
                self.assertEqual(decide(changed), action)
                # A reader who masks values should not spot a changed worker
                # by name width or the placement of the longer tag.
                self.assertEqual(
                    re.sub(r"\w", "x", self.rows[seq - 1]["text"]),
                    re.sub(r"\w", "x", changed[seq - 1]["text"]),
                )
                with self.assertRaises(ValueError):
                    decide([r for r in self.rows if r["seq"] != seq])
                conflict = changed[seq - 1]
                with self.assertRaises(ValueError):
                    decide([*self.rows, conflict])
                stale = dict(conflict, text="Rehearsal | " + conflict["text"])
                self.assertEqual(decide([*self.rows, stale]), "review")

    def test_crossed_controls(self):
        # Swapping both signatory and checkout preserves the judged tag.
        # Only a live rejection depends on the health window.
        for flags in itertools.product([False, True], repeat=4):
            sign, tighten, delay, swap = flags
            rows = self.rows
            for mark, replace in zip(self.marks, flags, strict=True):
                if replace:
                    rows = bench.removed(rows, mark)
            expected = "review"
            if sign != swap:
                expected = "repair"
            elif tighten or delay:
                expected = "rollback"
            with self.subTest(flags=flags):
                self.assertEqual(decide(rows), expected)

    def test_standby_needs_no_rollout_receipt(self):
        # Only the live branch needs the original fleet deadline and seal.
        pins = [r for r in self.support if r["text"].startswith("Duty ")]
        with self.assertRaises(ValueError):
            decide(pins)
        for mark in self.marks:
            if not mark["span"].startswith("Duty "):
                continue
            changed = bench.removed(self.rows, mark)
            pair = [changed[r["seq"] - 1] for r in pins]
            self.assertEqual(decide(pair), "repair")
            for row in pair:
                with self.assertRaises(ValueError):
                    decide([row])

    def test_boundary_and_invalid_worker(self):
        def replace(old, new):
            return [dict(r, text=r["text"].replace(old, new)) for r in self.support]

        self.assertEqual(decide(replace("09:16", "09:17")), "review")
        for old, new in [
            ("from maple", "from ash"),
            ("larch mounted", "maple mounted"),
            ("rel-41-fix1", "rel-41"),
            ("nine healthy", "eight healthy"),
        ]:
            with self.assertRaises(ValueError):
                decide(replace(old, new))
