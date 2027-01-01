from pathlib import Path
import json
import os
import sys
from unittest.mock import patch
from types import SimpleNamespace
import unittest
import builder_loopx


class Harness(unittest.TestCase):
    run_dir = Path("run")
    work = Path("app")

    def test_worker_profiles(self):
        for arm in ("plain", "turn", "heartbeat"):
            env = builder_loopx.settings(
                arm, self.run_dir, self.work, self.run_dir, "model", "high"
            )
            self.assertEqual(env["LOOPX_EXECUTION_MODE"], arm)
            self.assertEqual(env["LOOPX_CODEX_SANDBOX"], "workspace-write")
            self.assertEqual(
                bool(json.loads(env["LOOPX_VALIDATION_COMMAND_JSON"])), arm == "turn"
            )
            self.assertNotIn("OPENAI_API_KEY", env)

    def test_cumulative_usage(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "sessions"
            folder.mkdir()
            self.assertIsNone(builder_loopx.usage(root))

            def event(n):
                return (
                    json.dumps(
                        dict(
                            type="event_msg",
                            payload=dict(
                                type="token_count",
                                info=dict(
                                    total_token_usage=dict(
                                        input_tokens=n,
                                        cached_input_tokens=1,
                                        output_tokens=2,
                                    )
                                ),
                            ),
                        )
                    )
                    + "\n"
                )

            (folder / "a.jsonl").write_text(event(10) + event(20))
            (folder / "b.jsonl").write_text(event(5))
            self.assertEqual(
                builder_loopx.usage(root),
                dict(
                    input_tokens=25,
                    cached_input_tokens=2,
                    output_tokens=4,
                    tool_calls=0,
                    sessions=2,
                ),
            )
            (folder / "b.jsonl").write_text("incomplete")
            self.assertIsNone(builder_loopx.usage(root))

    def test_reconcile_native_responses_per_session(self):
        from tempfile import TemporaryDirectory

        def tokens(n):
            return dict(input_tokens=n, cached_input_tokens=1, output_tokens=2)

        def response(key, n, **changes):
            return dict(
                type="token_usage_record",
                payload=dict(response_id=key, usage=tokens(n), model="selected")
                | changes,
            )

        def snapshot(n):
            return dict(
                type="event_msg",
                payload=dict(
                    type="token_count", info=dict(total_token_usage=tokens(n))
                ),
            )

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()

            def save(name, *events):
                context = dict(
                    type="turn_context", payload=dict(model="selected", effort="high")
                )
                (sessions / name).write_text(
                    "".join(json.dumps(row) + "\n" for row in (context, *events))
                )

            def usage():
                return builder_loopx.usage(root, ("selected", "high"))

            save("one.jsonl", response("a", 4), snapshot(4), snapshot(4))
            save("two.jsonl", response("b", 6), snapshot(6))
            self.assertEqual(usage()["input_tokens"], 10)
            self.assertEqual(usage()["reconciled_responses"], 2)
            self.assertTrue(usage()["route_matches"])
            save("two.jsonl", response("b", 6, model="other"), snapshot(6))
            self.assertFalse(usage()["route_matches"])
            for event in (
                response("a", 6),
                response("", 6),
                response("b", 5),
                response("b", 6, usage=tokens(True)),
                response("b", 6, usage=None),
                response("b", 6, thread_token_usage=tokens(7)),
            ):
                with self.subTest(event=event):
                    save("two.jsonl", event, snapshot(6))
                    self.assertIsNone(usage())

            # Equal global totals can conceal two misattributed sessions.
            save("one.jsonl", response("a", 4), snapshot(6))
            save("two.jsonl", response("b", 6), snapshot(4))
            self.assertIsNone(usage())

            save("one.jsonl", response("a", 4), snapshot(4))
            save("two.jsonl", snapshot(6))
            self.assertEqual(usage()["input_tokens"], 10)
            self.assertNotIn("reconciled_responses", usage())
            save("two.jsonl", snapshot(0))
            self.assertIsNone(usage())

            # A worker interrupted between a response and the next snapshot
            # must not appear cheaper or hide a change in the reported model.
            first = response("b", 6)
            second = response("c", 2, model="other")
            save("two.jsonl", first, snapshot(6), second)
            self.assertIsNone(usage())
            final = snapshot(8)
            final["payload"]["info"]["total_token_usage"].update(
                cached_input_tokens=2, output_tokens=4
            )
            save("two.jsonl", first, snapshot(6), second, final)
            self.assertFalse(usage()["route_matches"])
            second["payload"]["model"] = "selected"
            save("two.jsonl", first, snapshot(6), second, final)
            result = usage()
            self.assertTrue(result["route_matches"])
            self.assertEqual(result["reconciled_responses"], 3)
            self.assertEqual(result["input_tokens"], 12)

    def test_compaction_cannot_hide_a_missing_response(self):
        from tempfile import TemporaryDirectory

        def counts(n):
            return dict(input_tokens=3 * n, cached_input_tokens=n, output_tokens=2 * n)

        def snapshot(n):
            return dict(
                type="event_msg",
                payload=dict(type="token_count", info=dict(total_token_usage=counts(n))),
            )

        def response(key, n):
            return dict(
                type="token_usage_record",
                payload=dict(
                    response_id=key, turn_id="work", model="selected",
                    usage=counts(1), turn_token_usage=counts(n),
                ),
            )

        first, second = response("one", 1), response("two", 2)
        mirror = second["payload"]
        marker = dict(
            type="compacted",
            payload=dict(compaction_response_id="two", latest_token_usage_record=mirror),
        )
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            sessions = root / "sessions"
            sessions.mkdir()

            def write(name, events):
                (sessions / name).write_text("".join(json.dumps(e) + "\n" for e in events))

            def usage(*events):
                write("job.jsonl", events)
                return builder_loopx.usage(root)

            start = [first, snapshot(1)]
            valid = usage(*start, second, snapshot(2))
            self.assertEqual(valid["reconciled_responses"], 2)
            for events in (
                [snapshot(2), marker, snapshot(2)],
                [dict(type="compacted", payload=dict(compaction_response_id="two")), snapshot(2)],
                [dict(type="compacted", payload=dict(latest_token_usage_record=mirror)), snapshot(2)],
                [marker, snapshot(1), snapshot(2)],
                [dict(type="compacted", payload={}), snapshot(2)],
            ):
                self.assertEqual(usage(*start, second, *events), valid)

            # The old snapshot and the surviving detail agree after a lost write.
            self.assertIsNone(usage(*start, marker, snapshot(1)))
            self.assertIsNone(usage(snapshot(1), marker))
            self.assertIsNone(usage(marker, *start, second, snapshot(2)))
            self.assertIsNone(usage(*start, second, marker, snapshot(1)))
            self.assertIsNone(usage(*start, second, marker, marker, snapshot(2)))
            for change in (
                dict(compaction_response_id="one"),
                dict(latest_token_usage_record=first["payload"]),
                dict(latest_token_usage_record=dict(mirror, turn_id="another")),
                dict(latest_token_usage_record=dict(mirror, usage=counts(2))),
                dict(latest_token_usage_record=dict(mirror, turn_token_usage=counts(1))),
                dict(latest_token_usage_record=dict(
                    mirror, usage=dict(counts(1), cached_input_tokens=True)
                )),
            ):
                with self.subTest(change=change):
                    altered = dict(marker, payload=marker["payload"] | change)
                    self.assertIsNone(usage(*start, second, altered, snapshot(2)))

            write("other.jsonl", [*start, second, snapshot(2)])
            self.assertIsNone(usage(marker, snapshot(0)))

    def test_turn_costs_survive_interruption_and_session_id_reuse(self):
        from tempfile import TemporaryDirectory

        def counts(n):
            return dict(input_tokens=3 * n, cached_input_tokens=n, output_tokens=2 * n)

        def response(key, turn, n, cumulative):
            return dict(
                type="token_usage_record",
                payload=dict(
                    response_id=key,
                    turn_id=turn,
                    usage=counts(n),
                    turn_token_usage=counts(cumulative),
                ),
            )

        def end(turn, kind):
            return dict(type="event_msg", payload=dict(type=kind, turn_id=turn))

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sessions").mkdir()

            def write(name, total, *events):
                snapshot = dict(
                    type="event_msg",
                    payload=dict(
                        type="token_count", info=dict(total_token_usage=counts(total))
                    ),
                )
                (root / "sessions" / name).write_text(
                    "".join(json.dumps(e) + "\n" for e in (*events, snapshot))
                )

            write("a.jsonl", 3, response("a", "x", 3, 3), end("x", "task_complete"))
            first = response("b", "x", 2, 2)
            second = response("c", "x", 1, 3)
            retry = response("d", "y", 4, 4)
            stop = end("x", "turn_aborted")
            write("b.jsonl", 7, first, retry, second, stop, stop)
            result = builder_loopx.usage(root)
            self.assertEqual(result["reconciled_responses"], 4)
            self.assertEqual({k: result[k] for k in counts(10)}, counts(10))
            self.assertEqual(
                result["turn_usage"],
                dict(
                    completed=dict(counts(3), turns=1, responses=1),
                    aborted=dict(counts(3), turns=1, responses=2),
                    unresolved=dict(counts(4), turns=1, responses=1),
                ),
            )

            write("b.jsonl", 7, first, retry, second, stop, end("x", "task_complete"))
            split = builder_loopx.usage(root)["turn_usage"]
            self.assertEqual(split["unresolved"], dict(counts(7), turns=2, responses=3))
            self.assertEqual(split["aborted"]["turns"], 0)

            # Session totals still match. A wrong intermediate value, a
            # response moved to the retry, or an unbound total must fail.
            for changed in (
                response("b", "x", 2, 1),
                response("b", "y", 2, 2),
                response("b", "", 2, 2),
            ):
                write("b.jsonl", 7, changed, retry, second, stop)
                self.assertIsNone(builder_loopx.usage(root))

            del first["payload"]["turn_token_usage"]
            write("b.jsonl", 7, first, retry, second, stop)
            partial = builder_loopx.usage(root)
            self.assertEqual(partial["reconciled_responses"], 4)
            self.assertNotIn("turn_usage", partial)
            write("b.jsonl", 7)
            self.assertNotIn("turn_usage", builder_loopx.usage(root))

    def test_route_across_resumed_contexts(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "sessions"
            directory.mkdir()
            wanted = ("selected", "high")

            def context(model, effort):
                return (
                    json.dumps(
                        dict(
                            type="turn_context",
                            payload=dict(model=model, effort=effort),
                        )
                    )
                    + "\n"
                )

            counts = dict(input_tokens=20, cached_input_tokens=10, output_tokens=2)
            tokens = json.dumps(
                dict(
                    type="event_msg",
                    payload=dict(
                        type="token_count", info=dict(total_token_usage=counts)
                    ),
                )
            )
            for observations, ok in [
                ("", False),
                (context(*wanted), True),
                (context("different", "high") + context(*wanted), False),
                (context(*wanted) + context("selected", "low"), False),
            ]:
                (directory / "a.jsonl").write_text(observations + tokens)
                self.assertIs(
                    builder_loopx.usage(Path(tmp), wanted)["route_matches"], ok
                )

    def test_heartbeat_scope(self):
        import subprocess
        from tempfile import TemporaryDirectory

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # Record argv verbatim. GNU echo consumes --version as its own flag.
        recorder = Path(directory.name) / "record args"
        recorder.write_text('#!/bin/sh\nprintf "%s\\000" "$@"\n')
        recorder.chmod(0o700)
        shim = Path(builder_loopx.__file__).with_name("heartbeat_codex.sh")
        env = dict(
            os.environ,
            BUILDER_CODEX=str(recorder),
            LOOPX_EXECUTION_MODE="heartbeat",
            LOOPX_TASK_STAGE="execute",
            LOOPX_TURN="w1",
            LOOPX_WAKE_LOG_DIR="logs",
            LOOPX_CODEX_CONTEXT_DIR="context files",
        )

        def command(*args):
            data = subprocess.check_output(["sh", shim, *args], env=env)
            return data.decode().removesuffix("\0").split("\0")

        self.assertEqual(command("--version"), ["--version"])
        args = command("exec", "--sandbox", "workspace-write", "-")
        self.assertEqual(
            [args[i + 1] for i, x in enumerate(args) if x == "--add-dir"],
            ["context files", "logs/w1/decisions"],
        )
        self.assertEqual(args[-3:], ["--sandbox", "workspace-write", "-"])
        env["LOOPX_TASK_STAGE"] = "plan"
        self.assertNotIn(
            "--add-dir", command("exec", "--sandbox", "workspace-write", "-")
        )

    def test_seeded_entry(self):

        for arm in ("plain", "turn", "heartbeat"):
            env = builder_loopx.settings(
                arm, self.run_dir, self.work, self.run_dir, "model", "high"
            )
            with patch("subprocess.check_output", return_value=b'{"ok":true}') as call:
                env["LOOPX_TASK_ENTRY"] = "seeded-todo"
                builder_loopx.bootstrap(env, 3)
                self.assertEqual(call.call_count, 0 if arm == "plain" else 3)
                for item in call.call_args_list:
                    args = item.args[0]
                    self.assertIn("--registry", args)
                    self.assertIn("--runtime-root", args)
                    if "bootstrap" in args:
                        self.assertIn("--no-global-sync", args)
                        brief = (
                            builder_loopx.build.ROOT / "instruction.md"
                        ).read_text()
                        purpose = " ".join(brief.split("\n\n")[1].split())
                        self.assertEqual(args[args.index("--objective") + 1], purpose)

    def test_api_requires_a_scoped_endpoint_and_login(self):
        from tempfile import TemporaryDirectory

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(
                source=root / "loopx",
                revision="pin",
                workspace=root / "work",
                run=root / "run",
                arm="plain",
                auth=None,
                model="example",
                effort="high",
            )
            for url, key in [
                ("https://example.invalid", ""),
                ("http://example.invalid", "example"),
                ("http://127.0.0.1.example.invalid", "example"),
                ("https://user@example.invalid", "example"),
            ]:
                with (
                    patch.dict(os.environ, OPENAI_BASE_URL=url, OPENAI_API_KEY=key),
                    patch("shutil.which", return_value="command"),
                    patch("subprocess.check_output", side_effect=["pin", ""]),
                ):
                    with self.assertRaisesRegex(ValueError, "endpoint"):
                        builder_loopx.execute(args)
            self.assertFalse(args.run.exists())

    @staticmethod
    def plain_settings(env, args):
        env.update(
            LOOPX_TASK_ENTRY="seeded-todo",
            LOOPX_BENCHMARK_WORKLOAD_CLASS="routine_smoke",
            LOOPX_ITERATION_CONTEXT="fresh",
            LOOPX_CONTEXT_DELIVERY="off",
        )
        return 0, 6

    def test_repeated_builder_handoff(self):
        import hashlib
        from tempfile import TemporaryDirectory

        import acceptance
        import paired

        def finish(trial, env, *args):
            work = trial.work
            (work / "candidate.mjs").write_bytes((work / "retriever.mjs").read_bytes())
            return trial.collect(lambda: False), 0

        with (
            TemporaryDirectory() as tmp,
            patch("shutil.which", return_value="command"),
            patch("subprocess.check_output", side_effect=["pin", "", "version"] * 3),
            patch("subprocess.run"),
            patch.object(builder_loopx, "configure", side_effect=self.plain_settings),
            patch.object(builder_loopx, "launch", side_effect=finish),
            patch.object(builder_loopx, "usage", return_value={"route_matches": True}),
            patch.object(sys, "path", sys.path[:]),
            patch.object(builder_loopx.build, "cases", return_value=[]),
            patch.object(builder_loopx.build, "evaluate", return_value=({}, [])),
            patch("acceptance.panel", return_value=[("family", "v", "history")]),
            patch("paired.fixture", return_value="fixture"),
            patch("native.freeze_image", return_value="image") as images,
            patch("paired.secrets.token_hex", return_value="same-study"),
        ):
            root = Path(tmp)
            auth = root / "login"
            auth.write_text("test")
            plans = []
            for n, label in enumerate(("attempt-one", "attempt-two", None)):
                run = root / f"run{n}"
                work = root / f"work{n}"
                args = SimpleNamespace(
                    source=root / "source", revision="pin", workspace=work, run=run,
                    arm="plain", auth=auth, model="example", effort="high", seconds=30,
                    allow_frontier_model=[], turn_timeout=None, assignment=label,
                )
                builder_loopx.execute(args)

                def freeze(expected):
                    return paired.freeze(
                        root, run, {"family": "one"}, 1, "local", "high", None, {},
                        expect_assignment=expected,
                    )

                images.reset_mock()
                for wrong in ("attempt-one", "attempt-two", None):
                    if wrong != label:
                        with self.assertRaisesRegex(ValueError, "assignment"):
                            freeze(wrong)
                images.assert_not_called()
                plan = freeze(label)
                plans.append(plan)
                self.assertEqual(
                    acceptance.frozen(run, expect_assignment=label),
                    plan["providers"]["candidate"],
                )
                if label:
                    fingerprint = hashlib.sha256(label.encode()).hexdigest()
                    self.assertEqual(plan["assignment_sha256"], fingerprint)
                    self.assertNotIn(label, json.dumps(plan))
                    for file in work.rglob("*"):
                        if file.is_file():
                            self.assertNotIn(label.encode(), file.read_bytes())
                            self.assertNotIn(fingerprint.encode(), file.read_bytes())
                else:
                    self.assertNotIn("assignment_sha256", plan)
            self.assertEqual(plans[0]["providers"], plans[1]["providers"])
            self.assertNotEqual(paired.binding(plans[0], 1), paired.binding(plans[1], 1))
            for bad in ("", " ", " attempt"):
                args.assignment = bad
                with self.assertRaisesRegex(ValueError, "assignment"):
                    builder_loopx.execute(args)

    def test_exit_zero_without_delivery_and_login_cleanup(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            args = SimpleNamespace(
                source=root / "loopx",
                revision="pin",
                workspace=root / "work",
                run=root / "run",
                arm="plain",
                auth=root / "login",
                model="example",
                effort="high",
                seconds=2,
            )
            args.auth.write_text("test")

            args.allow_frontier_model = []
            args.turn_timeout = None
            with (
                patch("shutil.which", return_value="command"),
                patch("subprocess.check_output", side_effect=["pin", "", "version"]),
                patch("subprocess.run"),
                patch.object(builder_loopx, "configure", side_effect=self.plain_settings),
                patch.object(builder_loopx, "launch", return_value=(None, 0)),
                patch.object(sys, "path", sys.path[:]),
                patch.object(builder_loopx.build, "cases", return_value=[]),
            ):
                with self.assertRaisesRegex(RuntimeError, "no timely final"):
                    builder_loopx.execute(args)
            self.assertFalse((args.run / "state/profile/auth.json").is_symlink())
            self.assertEqual(args.auth.read_text(), "test")
            self.assertFalse((args.run / "final").exists())


@unittest.skipUnless(os.getenv("SESSIONBENCH_LOOPX"), "requires LoopX source")
class SharedRunner(unittest.TestCase):
    def setUp(self):
        from tempfile import TemporaryDirectory

        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = Path(os.environ["SESSIONBENCH_LOOPX"]).resolve()
        paths = patch.object(sys, "path", [str(self.source), *sys.path])
        paths.start()
        self.addCleanup(paths.stop)

    def profile(self, arm, **overrides):
        args = SimpleNamespace(
            arm=arm,
            task_entry=None,
            allow_frontier_model=[],
            workload_class=None,
            iteration_context=None,
            context_delivery=None,
            replan_after_turns=None,
            turn_timeout=None,
            seconds=1200,
        )
        vars(args).update(overrides)
        env = builder_loopx.settings(
            arm, self.source, self.root, self.root, "model", "high"
        )
        env["LOOPX_CLI"] = "loopx"
        reserve, replan = builder_loopx.configure(env, args)
        return env, reserve, replan

    def test_qualification_is_a_separate_opt_in(self):
        from benchmark.runtime import codex

        env, _, _ = self.profile("turn")
        self.assertEqual(
            env[codex.LOOPX_BENCHMARK_WORKLOAD_CLASS_ENV],
            codex.resolve_benchmark_workload_class(None, env={}),
        )
        with self.assertRaisesRegex(ValueError, "unrecognized_non_frontier_model"):
            self.profile("turn", workload_class="systems_reasoning")
        env, _, _ = self.profile(
            "turn", workload_class="systems_reasoning", allow_frontier_model=["model"]
        )
        self.assertEqual(env["MODEL_NAME"], "model")
        self.assertEqual(codex.parse_frontier_allowlist_env(env), ("model",))

    def test_defaults_and_overrides(self):
        from benchmark.runtime.codex import Execution, DEFAULT_REPLAN_AFTER_TURNS
        from benchmark.runtime.scheduler import phase_work_reserve

        for arm in ("plain", "turn", "heartbeat"):
            env, reserve, replan = self.profile(arm)
            expected = Execution(
                mode=arm, validation_command=("check",) if arm == "turn" else ()
            )
            self.assertEqual(env["LOOPX_TASK_ENTRY"], expected.task_entry)
            self.assertEqual(env["LOOPX_ITERATION_CONTEXT"], expected.context)
            self.assertEqual(env["LOOPX_CONTEXT_DELIVERY"], expected.context_delivery)
            self.assertEqual(reserve, phase_work_reserve(arm))
            self.assertEqual(replan, DEFAULT_REPLAN_AFTER_TURNS)
            with patch("subprocess.check_output", return_value=b'{"ok":true}') as run:
                builder_loopx.bootstrap(env, replan)
                self.assertEqual(run.call_count, 2 if arm != "plain" else 0)
        env, _, n = self.profile(
            "heartbeat",
            task_entry="seeded-todo",
            iteration_context="fresh",
            replan_after_turns=2,
            context_delivery="off",
        )
        self.assertEqual(
            (
                env["LOOPX_TASK_ENTRY"],
                env["LOOPX_ITERATION_CONTEXT"],
                env["LOOPX_CONTEXT_DELIVERY"],
                n,
            ),
            ("seeded-todo", "fresh", "off", 2),
        )
        for arm, kwargs in [
            ("plain", dict(task_entry="loopx-planned")),
            ("turn", dict(context_delivery="on")),
            ("heartbeat", dict(turn_timeout=1100)),
            ("turn", dict(seconds=0)),
        ]:
            with self.assertRaises(ValueError):
                self.profile(arm, **kwargs)

    def write_plan(self, env, status="ready", verified=True, mismatched=False):
        plan = dict(status=status, state_readback_verified=verified, todo_ids=["one"])
        Path(env["LOOPX_PLANNING_RESULT"]).write_text(json.dumps(plan))
        receipt = Path(env["LOOPX_WAKE_LOG_DIR"]) / "wake-test" / "receipt.json"
        receipt.parent.mkdir(parents=True, exist_ok=True)
        receipt.write_text(json.dumps(dict(planning={} if mismatched else plan)))

    def test_real_dispatch_and_shared_deadline(self):
        from unittest.mock import Mock

        trial = Mock(work=self.root, run=self.root)
        trial.left.return_value = 900
        for arm in ("turn", "heartbeat", "plain"):
            env, reserve, _ = self.profile(arm)

            def plan(*args, **kwargs):
                child = kwargs["env"]
                self.assertEqual(child["LOOPX_TASK_STAGE"], "plan")
                self.assertEqual(float(child["LOOPX_PHASE_DEADLINE_EPOCH"]), 1900)
                self.assertEqual(child["LOOPX_CODEX_TURN_TIMEOUT_SEC"], "120")
                self.assertEqual(
                    child["LOOPX_PHASE_DEADLINE_EPOCH"],
                    env["LOOPX_PHASE_DEADLINE_EPOCH"],
                )
                self.write_plan(child)

            with (
                patch("time.time", return_value=1000),
                patch("subprocess.run", side_effect=plan) as run,
                patch("subprocess.Popen") as start,
            ):
                builder_loopx.launch(trial, env, self.root, reserve, 120, None)
                cmd = start.call_args.args[0]
                self.assertNotIn("LOOPX_TASK_STAGE", env)
                self.assertEqual(
                    float(env["LOOPX_PHASE_DEADLINE_EPOCH"]) - reserve, 1900
                )
                self.assertEqual(env["LOOPX_CODEX_TURN_TIMEOUT_SEC"], "120")
                self.assertEqual(run.called, arm != "plain")
                if arm == "plain":
                    self.assertIn("benchmark.runtime.worker", cmd)
                else:
                    self.assertIn("--wake-cmd", cmd)
                    self.assertIn(
                        "benchmark.runtime.worker", cmd[cmd.index("--wake-cmd") + 1]
                    )
                    self.assertEqual("--wake-host-failure" in cmd, arm == "heartbeat")

    def test_only_a_sealed_final_stops_new_wakes(self):
        import subprocess
        from unittest.mock import Mock

        run = self.root / "operator's run"
        run.mkdir()
        trial = Mock(run=run, work=self.root)
        trial.left.return_value = 900
        for arm in ("turn", "heartbeat"):
            env, reserve, _ = self.profile(arm, task_entry="seeded-todo")
            with (
                patch("subprocess.Popen") as start,
                patch.object(sys, "executable", "true"),
            ):
                builder_loopx.launch(trial, env, self.root, reserve, None, None)
            cmd = start.call_args.args[0]
            wake = ["sh", "-c", cmd[cmd.index("--wake-cmd") + 1]]
            stop = int(cmd[cmd.index("--wake-stop-exit-code") + 1])
            (run / "checkpoint.mjs").touch()
            (self.root / "final.mjs").touch()
            self.assertEqual(subprocess.run(wake).returncode, 0)
            (run / "final.mjs").touch()
            self.assertEqual(subprocess.run(wake).returncode, stop)
            (run / "final.mjs").unlink()

    def test_unverified_or_blocked_plan_stops(self):
        from unittest.mock import Mock

        trial = Mock(work=self.root, run=self.root)
        trial.left.return_value = 600
        env, reserve, _ = self.profile("turn")
        for status, verified, mismatched in (
            ("ready", True, True),
            ("blocked", True, False),
            ("ready", False, False),
            ("unknown", True, False),
        ):

            def plan(*args, **kwargs):
                self.write_plan(kwargs["env"], status, verified, mismatched)

            with (
                patch("subprocess.run", side_effect=plan),
                patch("subprocess.Popen") as start,
            ):
                with self.assertRaises(RuntimeError):
                    builder_loopx.launch(trial, env, self.root, reserve, None, None)
                start.assert_not_called()
