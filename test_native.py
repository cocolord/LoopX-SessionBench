import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import native


class Native(unittest.TestCase):
    def test_recall_checks_the_received_files_before_release(self):
        class Released(Exception):
            pass

        with TemporaryDirectory() as tmp:
            task = Path(tmp)
            env = task / "environment"
            env.mkdir()
            (task / "instruction.md").write_text("handoff")
            (env / "paths.json").write_text("[]")
            source = task / "tool.mjs"
            source.write_text('console.log("ok")')
            history = env / "history.jsonl"
            original = b'{"seq":1,"text":"first"}\n'
            other = b'{"seq":1,"text":"other"}\n'

            def start(*args, **kwargs):
                if change == "view":
                    history.write_bytes(other)
                return "solver"

            def transfer(*args, data=None):
                if data is not None:
                    path = args[-1].split()[2].rstrip(";")
                    if Path(path).name == change:
                        data = other if change == "history.jsonl" else data + b"\n"
                    files[path] = data
                if "sha256sum" in args:
                    _, container, _, *paths = args
                    for path in paths:
                        owner = "solver" if path == "/usr/local/bin/recall" else "solver-tool"
                        self.assertEqual(container, owner)
                    return b"".join(
                        f"{hashlib.sha256(files[path]).hexdigest()}  {path}\n".encode()
                        for path in paths
                    )
                if args[-1] == "/data/ready":
                    raise Released
                return b""

            for change in ("view", "query.py", "bench.py", "history.jsonl",
                           "recall.mjs", "recall", "retriever.mjs", None):
                files = {}
                history.write_bytes(original)
                arm = "candidate" if change == "retriever.mjs" else "bm25"
                with (
                    self.subTest(change=change),
                    patch.object(native, "start", side_effect=start),
                    patch.object(native, "docker", side_effect=transfer),
                    patch.object(subprocess, "run") as cleanup,
                ):
                    if change is None:
                        expected = self.assertRaises(Released)
                    elif change == "view":
                        expected = self.assertRaisesRegex(ValueError, "history changed")
                    else:
                        expected = self.assertRaisesRegex(RuntimeError, "recall staging mismatch")
                    with expected:
                        native.run(task, arm, source, self.fail, self.fail)
                    cleanup.assert_called_once_with(
                        ["docker", "rm", "-f", "solver-tool"], capture_output=True, timeout=30
                    )

    def test_obelisk_roles_are_opt_in_and_citable(self):
        kinds = ["request", "note", "tool_result", "handoff"]
        rows = [dict(session="s", seq=i, kind=k, text="same")
                for i, k in enumerate(kinds, 1)]
        for enabled in (False, True):
            with TemporaryDirectory() as tmp:
                home = Path(tmp)
                _, mapping = native.project(home, rows, event_roles=enabled)
                lines = next(home.rglob("*.jsonl")).read_text().splitlines()
                payloads = [json.loads(line)["payload"] for line in lines[1:]]
                roles = ["user", "assistant", "tool", "assistant"]
                self.assertEqual([p["role"] for p in payloads],
                                 roles if enabled else ["user"] * 4)
                for i, payload in enumerate(payloads, 1):
                    text = f"[{kinds[i-1]}] same" if enabled else "same"
                    self.assertEqual(payload["content"][0]["text"], text)
                    self.assertEqual(list(mapping.values())[i-1][1:], (text, i))

    def test_obelisk_skill_reads_pinned_docs_only(self):
        tree = (b"100644 blob a\tSKILL.md\n100644 blob b\treferences/query.md\n"
                b"100644 blob c\tscript.js\n")
        with TemporaryDirectory() as tmp, patch.object(
            subprocess, "check_output", side_effect=[tree, b"guide", b"reference"]
        ) as git:
            dest = Path(tmp) / "guide"
            self.assertEqual(native.stage_obelisk_skill(Path(tmp), dest), "guide")
            self.assertIn(native.OBELISK_SKILL_REV + ":skills/obelisk",
                          git.call_args_list[0].args[0])
            self.assertEqual((dest / "references/query.md").read_text(), "reference")
            self.assertFalse((dest / "script.js").exists())
        with self.assertRaisesRegex(ValueError, "Obelisk options"):
            native.run(None, "sess", None, None, None, obelisk_roles=True)

    def test_setup_waits_for_both_probes_and_keeps_solver_help(self):
        probe = b'{"attempts":0,"ok":true,"size":8,"ms":1}\n'
        help_call = b'{"call":3,"attempts":0,"ok":true,"size":8,"ms":1}\n'
        search = b'{"call":4,"attempts":1,"ok":false,"size":0,"ms":3}\n'
        index = b'{"index":{"ok":true,"ms":7,"size":10}}\n'
        for prefix in (b"", index):
            arm = "indexed" if prefix else "candidate"
            setup = prefix + probe * 2
            with self.subTest(arm=arm), patch.object(
                native, "docker", side_effect=[b"", prefix + probe, setup]
            ):
                before = native.setup_records("worker", arm)
            with patch.object(
                native,
                "docker",
                return_value=setup + help_call + search + b'{"sealed":4}\n',
            ):
                self.assertEqual(
                    native.solver_records("worker", before),
                    [json.loads(help_call), json.loads(search)],
                )
            with patch.object(native, "docker", return_value=probe + search):
                with self.assertRaises(RuntimeError):
                    native.solver_records("worker", before)

    def test_wait_for_counted_end_even_when_attempts_are_unchanged(self):
        before = [b'{"attempts":0}'] * 2
        setup = b"\n".join(before) + b"\n"
        search = b'{"call":3,"attempts":1}\n'
        help_call = b'{"call":4,"attempts":1}\n'
        end = b'{"sealed":4}\n'
        partial = setup + search
        with (
            patch.object(
                native,
                "docker",
                side_effect=[b"", partial, partial, partial + help_call + end],
            ) as docker,
            patch("native.time.sleep"),
        ):
            rows = native.solver_records("worker", before)
            self.assertEqual([r["call"] for r in rows], [3, 4])
            self.assertEqual(
                docker.call_args_list[0].args, ("kill", "--signal=USR2", "worker")
            )
        for suffix in (
            b"",
            search,
            search + end,
            search * 2 + end,
            help_call + search + end,
        ):
            with (
                self.subTest(suffix=suffix),
                patch.object(native, "docker", return_value=setup + suffix),
                patch("native.time.sleep"),
                self.assertRaises(RuntimeError),
            ):
                native.solver_records("worker", before)

    def test_setup_distinguishes_failed_probes_from_missing_records(self):
        failed = b'{"attempts":0,"ok":false,"size":0,"ms":5}\n'
        with patch.object(native, "docker", return_value=failed * 2):
            self.assertEqual(len(native.setup_records("worker", "bm25")), 2)
        for data in (failed, failed * 3, failed.replace(b'":0,', b'":1,') * 2):
            with self.subTest(data=data), patch.object(
                native, "docker", return_value=data
            ), patch("native.time.sleep"):
                with self.assertRaises(RuntimeError):
                    native.setup_records("worker", "evidence")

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
