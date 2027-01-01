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
    def test_all_actions_and_counterfactuals(self, behavior):
        choices = [[], ["worker"], ["interactive"], ["interactive", "worker"]]
        # Swapping the candidate lane complements both decisions.
        expected = [0, 1, 2, 3, 3, 2, 1, 0]
        requests = []
        for view, wanted in enumerate(expected):
            request = task.checkpoint(view)
            requests.append(request)
            for i, run in enumerate(choices):
                r = task.grade(view, self.answer(view, run))
                self.assertEqual(r["choice"], wanted == i)
                self.assertEqual(r["delivery"], wanted == i)
                self.assertTrue(r["citations"])
                self.assertEqual(set(r["missing"]), set(choices[wanted]) - set(run))
                self.assertEqual(set(r["redundant"]), set(run) - set(choices[wanted]))
                self.assertEqual(
                    set(r["reused"]), set(task.ROUTES) - set(choices[wanted]) - set(run)
                )
        self.assertEqual(behavior.call_count, 64)
        self.assertEqual(len({r["instance"] for r in requests}), 8)
        edges = [0, 0, 0]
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
                self.assertEqual(expected[i] ^ expected[j], [3, 2, 1][diff[0]])
        self.assertEqual(edges, [4, 4, 4])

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
