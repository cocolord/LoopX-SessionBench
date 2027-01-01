from itertools import combinations
import shutil
import unittest
from unittest.mock import patch

import tree_coverage as task


class Coverage(unittest.TestCase):
    def answer(self, view, run):
        request = task.checkpoint(view)
        return dict(instance=request["instance"], run=run, evidence=[1, 2, 3, 4, 5])

    @patch("tree_coverage.tree.behavior", return_value=True)
    def test_result_assignments(self, behavior):
        # Run masks, with worker=1 and interactive=2. Two passes can cover
        # the same gate. A pass on the other lane never changes the run set.
        expected = {
            ("interactive", "worker"): [0, 1, 2, 3, 3, 2, 1, 0],
            ("worker", "interactive"): [0, 2, 1, 3, 3, 1, 2, 0],
            ("interactive", "interactive"): [1, 1, 1, 3, 3, 1, 1, 1],
            ("worker", "worker"): [2, 2, 2, 3, 3, 2, 2, 2],
        }
        choices = [[], ["worker"], ["interactive"], ["interactive", "worker"]]
        instances = set()
        requests = []
        for view in task.VIEWS:
            original = task.checkpoint(view)
            requests.append(original)
            for checks, masks in expected.items():
                request = task.checkpoint(view, checks=checks)
                instances.add(request["instance"])
                history = request["history"]
                self.assertEqual(history[:3], original["history"][:3])
                self.assertEqual(
                    [(row["job"], row["gate"]) for row in history[3:]],
                    [("ash", checks[1]), ("oak", checks[0])],
                )
                for run in choices:
                    answer = dict(
                        instance=request["instance"], run=run, evidence=[1, 2, 3, 4, 5]
                    )
                    result = task.grade(view, answer, checks=checks)
                    wanted = set(choices[masks[view]])
                    self.assertEqual(result["choice"], set(run) == wanted)
                    self.assertTrue(result["citations"])
                    self.assertEqual(
                        set(result["reused"]), set(task.ROUTES) - wanted - set(run)
                    )
                    self.assertEqual(result["delivery"], set(run) == wanted)
                    self.assertEqual(set(result["missing"]), wanted - set(run))
                    self.assertEqual(set(result["redundant"]), set(run) - wanted)
        self.assertEqual(len(instances), 32)

        self.assertEqual(behavior.call_count, 256)

        # Keep the original 12 single-field controls in the default panel.
        edges = [0, 0, 0]
        default = expected[task.ROUTES]
        for i, j in combinations(range(8), 2):
            a, b = requests[i], requests[j]
            self.assertEqual(a["history"][3:], b["history"][3:])
            self.assertEqual(
                {k: v for k, v in a.items() if k not in ("instance", "history")},
                {k: v for k, v in b.items() if k not in ("instance", "history")},
            )
            diff = [
                n for n, (x, y) in enumerate(zip(a["history"], b["history"])) if x != y
            ]
            if len(diff) == 1:
                edges[diff[0]] += 1
                self.assertEqual(default[i] ^ default[j], [3, 2, 1][diff[0]])
        self.assertEqual(edges, [4, 4, 4])

    @patch("tree_coverage.tree.behavior")
    def test_wrong_receipt_assignment_rejected_before_audit(self, behavior):
        # Both jobs checked the old build. Same answer, different receipts.
        answer = self.answer(3, ["interactive", "worker"])
        for checks in [("worker", "interactive"), ("worker",), ("unknown", "worker")]:
            with self.assertRaises(ValueError):
                task.grade(3, answer, checks=checks)
        behavior.assert_not_called()

    @patch("tree_coverage.tree.behavior")
    def test_invalid_submissions_do_not_run(self, behavior):
        for patch_fields in (
            dict(instance=task.checkpoint(1)["instance"]),
            dict(run=None),
            dict(run="worker"),
            dict(run=[{}]),
            dict(run=["worker"] * 2),
            dict(run=["both"]),
            dict(audit=True),
        ):
            with self.assertRaises(ValueError):
                task.grade(0, dict(self.answer(0, []), **patch_fields))
        behavior.assert_not_called()

    @patch("tree_coverage.tree.behavior")
    def test_reused_gate_still_requires_audit(self, behavior):
        behavior.side_effect = [True, False]
        r = task.grade(0, self.answer(0, []))
        self.assertTrue(r["choice"])
        self.assertFalse(r["delivery"])
        behavior.side_effect = RuntimeError("missing worker observations")
        with self.assertRaises(RuntimeError):
            task.grade(0, self.answer(0, []))

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_independent_citations_and_real_execution(self):
        a = self.answer(3, ["worker", "interactive"])
        r = task.grade(3, dict(a, evidence=[True, 2, 3, 4, 5]))
        self.assertTrue(r["delivery"])
        self.assertFalse(r["citations"])
        self.assertEqual(r["audit"], {"interactive": True, "worker": True})
