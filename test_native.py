import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

import native


class Native(unittest.TestCase):
    def test_grade(self):
        task = Path("example")
        for regression in (True, False):
            for canary in (True, False):
                for evidence in (True, False):
                    checks = dict(
                        regression=regression, canary=canary, evidence=evidence
                    )
                    reward = int(all(checks.values()))
                    payload = f"{reward}\n{json.dumps(checks)}".encode()
                    with patch.object(native, "docker", return_value=payload):
                        result = native.verify(task, b"submission")
                        self.assertEqual(result["full"], bool(reward))
                        self.assertEqual(result["common"], regression and canary)
        with patch.object(native, "docker", return_value=b"1\n{}"):
            with self.assertRaises(ValueError):
                native.verify(task, b"submission")
        self.assertTrue(native.verify(task, b"")["invalid"])

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires a trusted local Docker export"
    )
    def test_native_tools(self):
        task = Path(os.environ["SESSIONBENCH_NATIVE_TASK"])
        for arm, command, key in (
            (
                "sess",
                """sess '{"operation":"search","query":"test","limit":10}' | python -c 'import sys,json;print(len(json.load(sys.stdin)["context"]["hits"]))'""",
                "SESSIONBENCH_LOOPX",
            ),
            (
                "obelisk",
                """obelisk --search test --limit 17 | python -c 'import sys,json;print(len(json.load(sys.stdin)))'""",
                "SESSIONBENCH_OBELISK_PACKAGE",
            ),
            ("free", "wc -l </input/history.jsonl", None),
            ("state", "wc -c </input/history.jsonl", None),
        ):
            with self.subTest(arm=arm):
                lines = iter(["id -u; wc -c </input/history.jsonl", command, None])
                answers = []
                result = native.run(
                    task,
                    arm,
                    Path(os.environ[key]) if key else None,
                    lambda: next(lines),
                    answers.append,
                )
                self.assertTrue(result["invalid"])
                self.assertEqual(result["calls"], 2)
                uid, size = map(int, answers[1]["output"].split())
                self.assertEqual(uid, 1000)
                self.assertEqual(size > 0, arm == "free")
                self.assertEqual(answers[2]["code"], 0)
                self.assertEqual(int(answers[2]["output"]) > 5, arm != "state")
