"""Optional local integration check for a separately supplied trusted checkout."""

import os
import unittest

from explore import loopx_search


@unittest.skipUnless(
    os.environ.get("SESSIONBENCH_LOOPX"),
    "set SESSIONBENCH_LOOPX to a trusted LoopX checkout",
)
class Provider(unittest.TestCase):
    def test_capped_page_and_incomplete_input(self):
        root = os.environ["SESSIONBENCH_LOOPX"]
        rows = [
            dict(seq=i, session="desk", text=f"tide gauge sample {i}")
            for i in range(1, 101)
        ]
        ids, empty = loopx_search(root, rows, ["gauge", "absent"])
        self.assertEqual(ids, [100, 99, 98, 97, 96])
        self.assertEqual(empty, [])
        rows[0]["text"] = "gauge " * 100
        with self.assertRaises(ValueError):
            loopx_search(root, rows, ["gauge"])

    def test_equal_scores_follow_global_order_across_sessions(self):
        # The second session restarts the local turn counter at one.
        rows = [
            dict(seq=i, session="early" if i <= 8 else "late", text="tide gauge")
            for i in range(1, 13)
        ]
        root = os.environ["SESSIONBENCH_LOOPX"]
        self.assertEqual(loopx_search(root, rows, ["gauge"]), [[12, 11, 10, 9, 8]])

    def test_dense_session_import_precedes_search(self):
        rows = [
            dict(seq=i, session="b" if i == 2 else "a", text=f"sample {i}")
            for i in range(1, 704)
        ]
        rows[-1]["text"] = "last checkpoint"
        self.assertEqual(
            loopx_search(os.environ["SESSIONBENCH_LOOPX"], rows, ["checkpoint"]),
            [[703]],
        )
