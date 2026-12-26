import unittest
from unittest.mock import patch

from audit_decisions import audit, decision_bounds, observe
from executable import CASES


def report(seq, *variants, name="example.py::test_release"):
    return dict(seq=seq, text=name + "".join(f"\n[{v}] FAILED" for v in variants))


class DecisionProbe(unittest.TestCase):
    def test_alternative_decisions_keep_addresses_and_counts(self):
        for family, cases, expected in [
            ("adoption-canary", [[["x", "y"], ["z"]], [["x", "y"], ["y"]]], ["z", "y"]),
            (
                "review-page-drift",
                [
                    [
                        ["x-file", "x-sqlite"],
                        ["x-file", "x-sqlite", "a-file", "a-sqlite"],
                    ],
                    [
                        ["a-file", "a-sqlite"],
                        ["x-file", "x-sqlite", "a-file", "a-sqlite"],
                    ],
                ],
                ["a", "x"],
            ),
            (
                "ledger-backout",
                [[["x", "y"], ["x", "z"]], [["x", "y"], ["z", "y"]]],
                ["y", "x"],
            ),
        ]:
            for observations, answer in zip(cases, expected, strict=True):
                early, late = observations
                neutral = dict(seq=12, text="FAILED another unrelated test")
                rows = [report(10, *early), neutral, report(24, *late)]
                result, seen, count = observe(family, rows, 2)
                self.assertEqual((result, count), (answer, 2))
                self.assertEqual([row["seq"] for row in seen], [10, 24])
                neutral["text"] = "retry passed"
                self.assertEqual(observe(family, rows, 2)[0], answer)

    def test_incomplete_or_ambiguous_reports(self):
        lone = report(1, "one")
        for pair in [
            [lone, report(2, "two")],
            [lone, report(2, "x", "x")],
            [lone, report(2, "x", "y", name="other.py::test_release")],
            [lone, dict(seq=2, text="unstructured ] FAILED")],
        ]:
            self.assertIsNone(observe("adoption-canary", pair, 5)[0])
        self.assertIsNone(observe("adoption-canary", [lone, report(2, "x", "y")], 1)[0])
        self.assertIsNone(
            observe("review-page-drift", [lone, report(2, "one", "a-file")], 2)[0]
        )
        self.assertIsNone(observe("ledger-backout", [lone, lone], 5)[0])
        self.assertIsNone(observe("ledger-backout", [], 5)[0])
        with self.assertRaises(ValueError):
            observe("ledger-backout", [], 0)

    def test_report_grades_after_selection(self):
        for family, case in CASES.items():
            result = audit(family, case, 5)
            self.assertEqual(len(result["views"]), 2)
            for row in result["views"]:
                self.assertLessEqual(row["retrieved"], 5)
                self.assertLessEqual(row["marked_events"], row["retrieved"])
                self.assertIsInstance(row["answered_after_withdrawal"], bool)
                if row["matches"] > row["retrieved"]:
                    self.assertEqual(row["status"], "abstained")

    def test_grade_does_not_supply_the_answer(self):
        family = "adoption-canary"
        rows = [report(10, "x", "y"), report(20, "z")]
        for limit, grades in [(2, ["correct", "wrong"]), (1, ["abstained"] * 2)]:
            with patch(
                "audit_decisions.views", return_value=([("z", rows), ("x", rows)], [20])
            ):
                result = audit(family, CASES[family], limit)
            self.assertEqual([r["status"] for r in result["views"]], grades)
            self.assertFalse(result["both_correct"])
            self.assertFalse(
                any(r["answered_after_withdrawal"] for r in result["views"])
            )

    def test_withdrawal_can_reveal_a_choice_or_still_overflow(self):
        case = CASES["adoption-canary"]
        first = report(7, "u", "v")
        other = report(11, "u", "v")
        late = report(14, "hidden-choice")
        noise = dict(seq=8, text="重试")
        rows = [first, noise, other, late]
        for limit, reason in [(1, "overflow"), (2, None)]:
            with patch("audit_decisions.views", return_value=([("x", rows)] * 2, [7])):
                result = audit("adoption-canary", case, limit)
            view = result["views"][0]
            self.assertEqual(view["abstention_reason"], "overflow")
            self.assertEqual(view["scan_bytes"], sum(len(r["text"]) for r in rows) + 4)
            self.assertEqual(
                view["text_bytes"], sum(len(r["text"]) for r in [first, other][:limit])
            )
            withdrawn = view["withdrawal"]
            self.assertEqual(withdrawn["abstention_reason"], reason)
            self.assertEqual(withdrawn["matches"], 2)
            self.assertEqual(
                withdrawn["scan_bytes"], view["scan_bytes"] - len(first["text"])
            )
            self.assertEqual(view["answered_after_withdrawal"], limit == 2)
            self.assertNotIn("status", withdrawn)
            self.assertNotIn("hidden-choice", str(result))

    def test_same_positions_can_contain_different_reports(self):
        case = CASES["adoption-canary"]
        prefix = [report(3, "u", "v")]
        pair = [(v, prefix + [report(9, v)]) for v in ("x", "y")]
        for limit in (1, 2):
            with patch("audit_decisions.views", return_value=(pair, [9])):
                result = audit("adoption-canary", case, limit)
            self.assertEqual(result["same_selection"], limit == 1)
            self.assertEqual(result["both_correct"], limit == 2)
            for view in result["views"]:
                self.assertEqual(
                    view["withdrawal"]["abstention_reason"], "inconclusive"
                )
                self.assertEqual(view["withdrawal"]["same_selection"], limit == 1)


class DecisionBounds(unittest.TestCase):
    @staticmethod
    def bounds(examples):
        return decision_bounds(
            (label, [dict(seq=i, text=v) for i, v in enumerate(row, 1)])
            for label, row in examples
        )

    def test_same_length_opposite_decision_and_no_spoilers(self):
        result = self.bounds([("ship", ["上线"]), ("wait", ["暂停"])])
        self.assertEqual(result["metadata"], 1)
        self.assertEqual(result["jsonl_bytes"], 1)
        self.assertEqual(result["adaptive"], [1, 2, 2, 2, 2])
        for secret in ("ship", "wait", "上线", "暂停"):
            self.assertNotIn(secret, str(result))

    def test_file_length_and_record_lengths_are_different_signals(self):
        # JSON escaping changes the file size without changing raw text length.
        escaped = self.bounds([("left", ['"']), ("right", ["a"])])
        self.assertEqual((escaped["jsonl_bytes"], escaped["metadata"]), (2, 1))
        moved = self.bounds([("left", ["aa", "b"]), ("right", ["a", "bb"])])
        self.assertEqual((moved["jsonl_bytes"], moved["metadata"]), (1, 2))

    def test_adaptive_choice_beats_every_fixed_pair(self):
        from itertools import product

        # Record one tells which of the other two contains the decision.
        rows = [(v[int(v[0]) + 1], v) for v in product("01", repeat=3)]
        self.assertEqual(self.bounds(rows)["adaptive"], [4, 6, 8, 8, 8])
        for i in range(3):
            fixed = [(label, v[:i] + v[i + 1 :]) for label, v in rows]
            self.assertLess(self.bounds(fixed)["adaptive"][2], 8)
        self.assertEqual(self.bounds(reversed(rows)), self.bounds(rows))

    def test_four_factors_and_indistinguishable_histories(self):
        from itertools import product

        rows = [(str(v.count("1") % 2), v) for v in product("01", repeat=4)]
        self.assertEqual(self.bounds(rows)["adaptive"], [8, 8, 8, 8, 16])
        tied = self.bounds([("one", "a"), ("one", "a"), ("two", "a")])
        self.assertEqual(tied["adaptive"], [2] * 5)
        self.assertEqual(tied["views"], 3)

    def test_misaligned_addresses_rejected(self):
        row = dict(seq=3, text="same")
        for other in ([], [dict(row, seq=4)], [row, row], [dict(row, seq=True)]):
            with self.assertRaises(ValueError):
                decision_bounds([("one", [row]), ("two", other)])
        with self.assertRaises(ValueError):
            decision_bounds([("one", [row, row]), ("two", [row, row])])

    def test_bounds_do_not_feed_the_reader(self):
        rows = [report(3, "a"), report(7, "b")]
        pair = [
            (label, rows + [dict(seq=9, text=text)])
            for label, text in [("one", "x"), ("two", "long")]
        ]
        with patch("audit_decisions.views", return_value=(iter(pair), [9])):
            result = audit("adoption-canary", CASES["adoption-canary"], 1)
        self.assertEqual(result["decision_bounds"]["jsonl_bytes"], 2)
        self.assertFalse(result["both_correct"])
        self.assertEqual([r["status"] for r in result["views"]], ["abstained"] * 2)
