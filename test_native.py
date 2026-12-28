import json
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

import native


class Native(unittest.TestCase):
    def test_bm25_worker_preserves_citations_after_omission(self):
        # Omit event 2. Positional access would show event 4 under ID 3
        # and run past the end of the history when querying event 4.
        history = [
            dict(seq=1, text="start"),
            dict(seq=3, text="fence active"),
            dict(seq=4, text="restore complete"),
        ]
        for query, seq, length, text in [
            ("fence", 3, 12, "active"),
            ("restore", 4, 16, "e comp"),
        ]:
            with self.subTest(query=query):
                args = [query, "--start", "6", "--chars", "6"]
                data = json.dumps(dict(history=history, argv=args))
                output = subprocess.check_output(
                    [sys.executable, "-m", "execution.query"],
                    input=data,
                    text=True,
                    cwd=native.ROOT,
                )
                self.assertEqual(
                    json.loads(output), dict(seq=seq, length=length, text=text)
                )

    def test_grade(self):
        task = Path("example")
        for regression in (True, False):
            for canary in (True, False):
                for evidence in (True, False):
                    checks = dict(
                        regression=regression, canary=canary, evidence=evidence
                    )
                    reward = int(all(checks.values()))
                    detail = dict(
                        stage="passed" if regression else "policy",
                        pytest_exit=0,
                        pytest_ms=210,
                        policy_ms=3,
                    )
                    payload = (
                        f"{reward}\n{json.dumps(checks)}\n{json.dumps(detail)}".encode()
                    )
                    with patch.object(native, "docker", return_value=payload):
                        result = native.verify(task, b"submission")
                        self.assertEqual(result["verification"], detail)
                        self.assertEqual(result["full"], bool(reward))
                        self.assertEqual(result["common"], regression and canary)
        with patch.object(native, "docker", return_value=b"1\n{}"):
            with self.assertRaises(ValueError):
                native.verify(task, b"submission")
        self.assertTrue(native.verify(task, b"")["invalid"])

    def test_only_verifier_exits_identify_guest_timeouts(self):
        with patch.object(native.subprocess, "run") as run:
            for code, stage in ((80, "pytest"), (81, "policy")):
                run.return_value.returncode = code
                run.return_value.stderr = b"untrusted output" * 100
                with self.assertRaisesRegex(
                    native.VerifierTimeout, f"^verifier timed out during {stage}$"
                ) as caught:
                    native.verify(Path("example"), b"submission")
                self.assertEqual(caught.exception.stage, stage)
                with self.assertRaises(RuntimeError):
                    native.docker("exec", "example", "recall")

            run.return_value.returncode = 1
            run.return_value.stderr = b"verifier timed out during pytest"
            with self.assertRaises(RuntimeError):
                native.verify(Path("example"), b"submission")
            run.side_effect = native.subprocess.TimeoutExpired("docker", 360)
            with self.assertRaises(native.subprocess.TimeoutExpired):
                native.verify(Path("example"), b"submission")

    def test_verifier_observations_cannot_change_the_grade_or_carry_logs(self):
        scores = dict(regression=False, canary=True, evidence=True)
        prefix = b"0\n" + json.dumps(scores).encode()
        valid = dict(stage="pytest", pytest_exit=1, pytest_ms=230, policy_ms=None)
        task = Path("example")
        for invalid in (
            None,
            {},
            dict(valid, stage="passed"),
            dict(valid, stage="report"),
            dict(valid, pytest_exit=True),
            dict(valid, policy_ms=0),
            dict(valid, pytest_ms=-1),
            dict(valid, pytest_ms=1.5),
            dict(valid, pytest_ms=10**20),
            dict(valid, output="raw text"),
        ):
            raw = prefix + b"\n" + json.dumps(invalid).encode()
            with patch.object(native, "docker", return_value=raw):
                with self.assertRaises(ValueError):
                    native.verify(task, b"submission")
        with patch.object(native, "docker", return_value=prefix):
            with self.assertRaisesRegex(ValueError, "missing verifier"):
                native.verify(task, b"submission")
        with patch.object(native, "docker", return_value=b"0\n"):
            self.assertEqual(
                native.verify(task, b"bad"), dict(full=False, invalid=True)
            )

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
