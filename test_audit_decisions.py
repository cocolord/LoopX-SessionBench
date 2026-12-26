import unittest
from unittest.mock import patch

from audit_decisions import audit, observe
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
