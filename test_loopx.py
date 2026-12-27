"""Optional local integration check for a separately supplied trusted checkout."""

import json
import os
from pathlib import Path
import subprocess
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

    def test_projection_audit_keeps_full_reads_separate_from_search(self):
        def audit_bytes(data):
            return subprocess.run(
                [
                    "node",
                    "--experimental-transform-types",
                    Path(__file__).with_name("loopx_session.mjs"),
                    os.environ["SESSIONBENCH_LOOPX"],
                    "--audit-projection",
                ],
                input=data,
                capture_output=True,
            )

        def audit(rows):
            return audit_bytes(
                b"".join(json.dumps(row).encode() + b"\n" for row in rows)
            )

        rows = [dict(seq=1, session="first", text="x" * 400)]
        clean = audit(rows)
        self.assertEqual(clean.returncode, 0, clean.stderr)
        self.assertEqual(json.loads(clean.stdout)["exact_index"], 1)
        tail = "suffix-only-marker"
        rows.append(dict(seq=2, session="second", text="y" * 8100 + tail))
        changed = audit(rows)
        self.assertEqual(changed.returncode, 2, changed.stderr)
        self.assertNotIn(tail.encode(), changed.stdout + changed.stderr)
        self.assertEqual(
            json.loads(changed.stdout),
            dict(
                events=2,
                exact_index=1,
                prefix_only=1,
                other_changes=0,
                full_reads=2,
                pages=3,
            ),
        )
        with self.assertRaises(ValueError):
            loopx_search(os.environ["SESSIONBENCH_LOOPX"], rows, [tail])

        # Normalization is a change too, even if all terms remain searchable.
        rows[1]["text"] = " leading whitespace"
        result = audit(rows)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["other_changes"], 1)
        for invalid in ([], rows[::-1], rows + rows):
            failed = audit(invalid)
            self.assertEqual(failed.returncode, 1)
            self.assertFalse(failed.stdout)

        # A replacement character is valid text. A corrupt byte is not.
        line = json.dumps(
            dict(seq=1, session="first", text="marker-\ufffd"), ensure_ascii=False
        ).encode()
        self.assertEqual(audit_bytes(line).returncode, 0)
        corrupt = audit_bytes(line.replace("\ufffd".encode(), b"\xff"))
        self.assertEqual(corrupt.returncode, 1)
        self.assertFalse(corrupt.stdout)
        self.assertNotIn(b"marker-", corrupt.stderr)
