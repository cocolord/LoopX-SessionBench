"""Exercise the last observation and deadline without spending model tokens."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import acceptance
import executable
import flash_solver
import native
from test_acceptance import trial


class Submission(unittest.TestCase):
    def exercise(
        self, answer, *, late=False, arm="evidence", early=False,
        prior=b"[1]", stdout=b"hits", stderr=b""
    ):
        now = [0]
        replies = []
        sealed = []
        observed = []
        probe = b'{"attempts":0,"ok":true,"size":7,"ms":1}\n'
        search = b'{"call":3,"attempts":1,"ok":true,"size":4,"ms":2}\n'
        snapshots = iter([probe, probe * 2])

        def docker(command, *args, **kwargs):
            if command == "logs":
                if replies:
                    return probe * 2 + search + b'{"sealed":3}\n'
                return next(snapshots)
            return b"help"

        def receive():
            if len(replies) == 1:
                return None if early else "lookup"
            self.assertEqual(len(replies), 2)
            self.assertIn("final_only", replies[-1])
            if late:
                now[0] = 10
            return answer

        with TemporaryDirectory() as tmp:
            task = Path(tmp) / "review-page-drift" / "view"
            env = task / "environment"
            env.mkdir(parents=True)
            case = executable.CASES[task.parent.name]
            (task / "instruction.md").write_text(case.instruction())
            (env / "history.jsonl").write_text("")
            (env / "paths.json").write_text("[]")
            (task / "tests").mkdir()
            (task / "tests/key.json").write_text('{"ids":[1,2,3,4,5]}')
            with (
                patch.object(native, "budget", return_value=(1, 10)),
                patch.object(native, "start", return_value="unit"),
                patch.object(native, "attach_candidate", return_value="hash"),
                patch.object(native, "docker", side_effect=docker),
                patch.object(native, "freeze_edits", return_value={"file": "before"}),
                patch.object(native.time, "monotonic", side_effect=lambda: now[0]),
                patch.object(
                    native.time,
                    "perf_counter",
                    side_effect=[0, 2, 5, 6, 8, 25]
                    if arm == "evidence"
                    else [0, 2, 8, 25],
                ),
                patch.object(native, "collect", return_value=prior),
                patch.object(
                    native.subprocess,
                    "run",
                    return_value=subprocess.CompletedProcess([], 0, stdout, stderr),
                ) as run,
                patch.object(native, "verify", return_value={}),
            ):
                receipt = native.run(
                    task, arm, None, receive, replies.append, on_seal=sealed.append,
                    on_before_final=observed.append,
                )
            self.assertEqual(observed, [None if early else prior])
            if early:
                self.assertEqual(receipt["calls"], 0)
                return receipt, sealed[0]
            if arm == "evidence":
                self.assertEqual(receipt["recall_close_seconds"], 1)
                self.assertEqual(receipt["tool_calls"], 1)
                self.assertEqual(receipt["tool_bytes"], 4)
            self.assertEqual(receipt["setup_seconds"], 2)
            self.assertEqual(receipt["seconds"], now[0])
            self.assertEqual(receipt["grading_seconds"], 17)
            self.assertEqual(receipt["calls"], 1)
            self.assertEqual(receipt["protocol"], native.PROTOCOL)
            self.assertEqual(
                [c.kwargs["input"] for c in run.call_args_list if "input" in c.kwargs],
                [b"lookup"],
            )
            return receipt, sealed[0]

    def test_shell_output_is_the_delivered_text_not_recall_or_model_usage(self):
        empty, _ = self.exercise(None, early=True)
        self.assertEqual(empty["shell_output"], dict(replies=0, truncated=0, chars=0, utf8_bytes=0))
        text = "界" * 15999
        exact, _ = self.exercise(None, stdout=text.encode(), stderr=b"x")
        clipped, _ = self.exercise(None, stdout=text.encode(), stderr=b"xy")
        for row, count in ((exact, 0), (clipped, 1)):
            self.assertEqual(row["tool_bytes"], 4)
            self.assertEqual(row["shell_output"], dict(replies=1, truncated=count, chars=16000, utf8_bytes=47998))
        self.assertIsNone(acceptance.metering([{}], None)["observed_shell_output"])
        report = acceptance.metering([empty, exact, clipped, {}], None)
        self.assertEqual(report["shell_output_rows"], 3)
        self.assertEqual(report["observed_shell_output"], dict(replies=2, truncated=1, chars=32000, utf8_bytes=95996))
        for bad in (
            None, {}, {"replies": 2}, {"truncated": True}, {"chars": 15999},
            {"chars": 16001}, {"utf8_bytes": 15999}, {"utf8_bytes": 64001},
        ):
            value = dict(clipped["shell_output"], **bad) if bad else bad
            with self.assertRaisesRegex(ValueError, "shell output"):
                acceptance.metering([dict(clipped, shell_output=value)], None)

    def test_missing_shell_reply_requires_a_deadline_exit(self):
        row, _ = self.exercise(None, stdout=b"")
        counts = row["shell_output"]
        self.assertEqual(counts, dict(replies=1, truncated=0, chars=0, utf8_bytes=0))
        missing = dict(row, shell_output=dict(counts, replies=0))
        for bad in (missing, dict(missing, calls=2, timed_out=True)):
            with self.assertRaisesRegex(ValueError, "shell output"):
                acceptance.metering([bad], None)
        # The final data-only answer may itself arrive late after all replies.
        late, _ = self.exercise(None, late=True)
        self.assertTrue(late["timed_out"])
        self.assertEqual(acceptance.metering([late], None)["observed_shell_output"]["replies"], 1)

    def test_export_before_final_is_not_the_last_answer(self):
        correct = [1, 2, 3, 4, 5]
        raw = json.dumps(correct).encode()
        self.assertTrue(self.exercise(correct, prior=b"")[0]["evidence"])
        self.assertFalse(self.exercise([1], prior=raw)[0]["evidence"])
        self.assertTrue(self.exercise([1], prior=raw, late=True)[0]["evidence"])
        self.assertEqual(self.exercise(None, prior=raw)[1], raw)
        self.assertIsNone(self.exercise(None, early=True)[0]["sealed_at"])

    def test_one_data_only_reply(self):
        self.assertTrue(self.exercise([1, 2, 3, 4, 5])[0]["evidence"])
        self.assertEqual(self.exercise(None)[1], b"[1]")
        self.assertTrue(self.exercise("echo forged")[0]["invalid"])
        row, data = self.exercise([1, 2, 3, 4, 5], late=True)
        self.assertEqual(data, b"[1]")
        self.assertTrue(row["timed_out"])
        self.assertEqual(row["sealed_at"], 0)

    def test_cannot_replace_frozen_files(self):
        gate = {"target": "ci", "evidence": [1]}
        self.assertEqual(
            json.loads(self.exercise(gate, arm="free")[1]),
            {"gate": gate, "files": {"file": "before"}},
        )
        self.assertEqual(self.exercise(dict(gate, files={}), arm="free")[1], b"invalid")

    def test_count_final_model_request_and_drop_excess_shells(self):
        def guest(task, arm, source, receive, send, **kw):
            send({"instruction": "start"})
            self.assertEqual(receive(), "lookup")
            send(dict(code=0, output="hits", truncated=False, final_only="final array"))
            self.assertEqual(receive(), [1, 2])
            return {}

        def api(key, messages, deadline, *, before_send, final):
            before_send(0, "a" * 64)
            if final:
                self.assertEqual(messages[-1]["content"], "final array")
                self.assertEqual(len(messages[2]["tool_calls"]), 1)
                msg = dict(content="[1,2]")
            else:
                msg = dict(
                    tool_calls=[
                        dict(
                            id=i,
                            function=dict(
                                name="shell", arguments='{"script":"lookup"}'
                            ),
                        )
                        for i in ("a", "b")
                    ]
                )
            return dict(
                model=flash_solver.MODEL,
                usage=dict(
                    prompt_tokens=5,
                    prompt_cache_hit_tokens=2,
                    prompt_cache_miss_tokens=3,
                    completion_tokens=1,
                ),
                choices=[dict(message=msg)],
            )

        with (
            patch.object(native, "run", guest),
            patch.object(native, "budget", return_value=(1, 300)),
            patch.object(flash_solver, "request", api),
        ):
            attempts = []

            def record(event, data):
                if event == "attempt":
                    attempts.append(data["final"])

            row = flash_solver.solve(None, "evidence", None, None, record)
        self.assertEqual(attempts, [False, True])
        self.assertEqual((row["request_attempts"], row["usage_responses"]), (2, 2))
        self.assertEqual(row["tokens"]["completion_tokens"], 2)

    def test_diagnostics_and_versions(self):
        row = trial(
            "a",
            invalid=True,
            sealed_at=None,
            full=False,
            common=False,
            regression=False,
            canary=False,
            evidence=False,
        )
        for changes, status in [
            ({}, "missing"),
            ({"seconds": 600}, "timeout"),
            ({"sealed_at": 1}, "invalid"),
        ]:
            report = acceptance.score(
                [("x", "a", row | changes), ("x", "b", trial("b"))], "a" * 64
            )
            self.assertEqual(report["outcomes"]["L2"], {status: 1, "passed": 1})
            self.assertEqual(report["paired_success"], 0)
        for change in [dict(protocol=native.PROTOCOL), dict(timed_out=True)]:
            with self.assertRaises(ValueError):
                acceptance.score(
                    [("x", "a", row | change), ("x", "b", trial("b"))], "a" * 64
                )

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires public Docker export"
    )
    def test_guest_file_freeze(self):
        task = Path(os.environ["SESSIONBENCH_NATIVE_TASK"])
        paths = json.loads((task / "environment/paths.json").read_text())
        commands = iter([f"echo marker > {paths[0]}", {"target": "ci", "evidence": []}])
        sealed = []
        with (
            patch.object(native, "budget", return_value=(1, 60)),
            patch.object(native, "verify", return_value={}),
        ):
            native.run(
                task,
                "state",
                None,
                lambda: next(commands),
                lambda msg: None,
                on_seal=sealed.append,
            )
        files = json.loads(sealed[0])["files"]
        self.assertEqual(set(files), set(paths))
        self.assertEqual(files[paths[0]], "marker\n")
