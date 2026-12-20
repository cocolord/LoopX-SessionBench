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
