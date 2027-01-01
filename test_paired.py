import hashlib
import json
import os
import shutil
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import executable
import native
import paired
from test_acceptance import trial


class Pairing(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.task = self.root / "exports/a/v"
        self.task.mkdir(parents=True)
        (self.task / "instruction.md").write_text("same handoff")
        self.entries = [
            (family, view, family + view) for family in "abc" for view in "vw"
        ]
        with (
            patch("acceptance.panel", return_value=self.entries),
            patch("native.freeze_image", return_value="sha256:" + "1" * 64),
            patch("acceptance.frozen", return_value="a" * 64),
            patch("paired.fixture", return_value=paired.fixture(self.task)),
        ):
            self.plan = paired.freeze(
                self.root / "exports",
                None,
                dict(a="one", b="one", c="two"),
                2,
                "local",
                "high",
                [2, 1, 4],
                {},
            )
        (self.root / "study.json").write_text(json.dumps(self.plan))

    def populate(self, arm, **changes):
        for n in (1, 2):
            for f, v, digest in self.entries:
                success = (f != "c") if arm == "candidate" else f == "c"
                row = trial(
                    digest,
                    arm=arm,
                    common=success,
                    full=success,
                    regression=success,
                    seconds=45 + n,
                    setup_seconds=2,
                    **(
                        {"index_build": dict(ok=True, ms=42, size=800)}
                        if arm == "indexed"
                        else {}
                    ),
                    protocol=native.PROTOCOL,
                    model="local",
                    effort="high",
                    tokens=dict(
                        prompt_tokens=3,
                        prompt_cache_hit_tokens=1,
                        prompt_cache_miss_tokens=2,
                        completion_tokens=1,
                    ),
                    image_id=self.plan["images"][f"{f}/{v}"],
                    **paired.binding(self.plan, n),
                    **changes,
                )
                path = self.root / arm / str(n) / f / v
                path.mkdir(parents=True)
                (path / "result").write_text(json.dumps(row))

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires public Docker export"
    )
    def test_recall_across_solver_batches(self):
        import flash_solver

        def api(key, messages, deadline, *, before_send, final):
            before_send(0, "a" * 64)
            last = messages[-1]
            scripts = []
            if last["role"] == "user":
                scripts = ["recall --help", "recall first; recall second"]
            elif "next page" in json.loads(last["content"])["output"]:
                scripts = ["recall page"]
            message = dict(role="assistant", content="")
            if scripts:
                message["tool_calls"] = [
                    dict(
                        id=str(i),
                        function=dict(
                            name="shell", arguments=json.dumps(dict(script=script))
                        ),
                    )
                    for i, script in enumerate(scripts)
                ]
            return dict(
                model=flash_solver.MODEL,
                choices=[dict(message=message)],
                usage=dict(
                    prompt_tokens=1,
                    prompt_cache_hit_tokens=0,
                    prompt_cache_miss_tokens=1,
                    completion_tokens=1,
                ),
            )

        module = self.root / "retriever.mjs"
        module.write_text("""import {readFileSync} from 'node:fs';
const {argv} = JSON.parse(readFileSync(0, 'utf8'));
console.log(argv[0] === 'second' ? 'next page' : 'ok');""")
        with patch.object(flash_solver, "request", api):
            row = flash_solver.solve(
                Path(os.environ["SESSIONBENCH_NATIVE_TASK"]),
                "candidate",
                module,
                None,
                lambda *_: None,
            )
        self.assertEqual(row["calls"], 3)
        self.assertEqual(row["tool_calls"], 4)
        self.assertEqual(row["recall_samples"], [2, 3])
        self.assertEqual(paired.recall_activity(row), "multiple_batches")
        self.assertTrue(row["invalid"])

    def test_invocations_are_not_model_decisions(self):
        for samples, attempts, calls, status in [
            (None, 2, 2, "unobserved"),
            ([0, 0], 0, 0, "unused"),
            ([0, 0], 0, 1, "help_only"),
            ([0, 4, 4], 4, 5, "one_batch"),
            ([2, 2, 4], 4, 5, "multiple_batches"),
            ([2, None, 4], 4, 5, "incomplete"),
            ([2], 4, 5, "incomplete"),
        ]:
            row = dict(
                calls=3,
                seconds=4,
                sampling_seconds=0.1,
                recall_samples=samples,
                recall_attempts=attempts,
                tool_calls=calls,
            )
            self.assertEqual(paired.recall_activity(row), status)
        for invalid in ([True], [-1], [5], [2, 1], [1, 2, 3, 4]):
            with self.assertRaises(ValueError):
                paired.recall_activity(dict(row, recall_samples=invalid))

    def test_verifier_observations_and_replayed_solver_attempts(self):
        self.populate("free")
        one, two = (self.root / f"free/{n}/a/v/result" for n in (1, 2))
        observed = dict(stage="pytest", pytest_exit=1, pytest_ms=823, policy_ms=None)
        row = json.loads(one.read_text())
        one.write_text(json.dumps(dict(row, verification=observed)))
        arm = paired.report(self.root, self.plan)["arms"]["free"]
        self.assertEqual(arm["verifier_stages"], {"pytest": 1, "unobserved": 11})
        self.assertIsNone(arm["cost"]["observed_grading_seconds"])
        self.assertEqual(arm["cost"]["grading_timed_rows"], 0)
        for bad in (-1, False, None, float("inf"), float("nan")):
            one.write_text(json.dumps(dict(row, grading_seconds=bad)))
            with self.assertRaisesRegex(ValueError, "invalid grading time"):
                paired.report(self.root, self.plan)
        one.write_text(json.dumps(dict(row, verification=observed, grading_seconds=17)))
        timed = paired.report(self.root, self.plan)["arms"]["free"]
        self.assertEqual(timed["cost"]["observed_grading_seconds"], 17)
        self.assertEqual(timed["cost"]["grading_timed_rows"], 1)
        self.assertEqual(timed, dict(arm, cost=timed["cost"]))
        duplicate = dict(row, verification=dict(observed, pytest_ms=960))
        duplicate.update(paired.binding(self.plan, 2))
        two.write_text(json.dumps(duplicate))
        with self.assertRaisesRegex(ValueError, "replayed trial"):
            paired.report(self.root, self.plan)
        one.write_text(
            json.dumps(dict(row, verification=dict(observed, stage="passed")))
        )
        with self.assertRaisesRegex(ValueError, "verifier observation"):
            paired.report(self.root, self.plan)

    def test_final_recall_cost_is_separate_and_cannot_create_another_attempt(self):
        self.populate("candidate")
        one, two = (self.root / f"candidate/{n}/a/v/result" for n in (1, 2))
        row = json.loads(one.read_text())

        def cost():
            return paired.report(self.root, self.plan)["arms"]["candidate"]["cost"]

        self.assertIsNone(cost()["observed_recall_close_seconds"])
        for bad in (-1, False, None, float("nan"), float("inf")):
            one.write_text(json.dumps(dict(row, recall_close_seconds=bad)))
            with self.assertRaisesRegex(ValueError, "invalid recall close time"):
                cost()
        one.write_text(json.dumps(dict(row, recall_close_seconds=0.125)))
        self.assertEqual(cost()["recall_close_timed_rows"], 1)
        self.assertEqual(cost()["observed_recall_close_seconds"], 0.125)
        two.write_text(
            json.dumps(
                dict(row, recall_close_seconds=0.25, **paired.binding(self.plan, 2))
            )
        )
        with self.assertRaisesRegex(ValueError, "replayed trial"):
            cost()

    def test_coupled_lineages_missing_arms_cost(self):
        self.populate("candidate")
        self.populate("free")
        scores = paired.report(self.root, self.plan)
        self.assertEqual(
            scores["arms"]["candidate"]["recall_activity"], {"unobserved": 12}
        )
        self.assertNotIn("recall_activity", scores["arms"]["free"])
        contrast = scores["candidate_minus_control"]["free"]
        self.assertEqual(contrast["wins"], 4)
        self.assertEqual(contrast["losses"], 2)
        self.assertAlmostEqual(contrast["lift"], 1 / 3)
        self.assertEqual(contrast["leave_one_lineage_out"], [-1, 1])
        self.assertIsNone(scores["candidate_minus_control"]["oracle"])
        self.assertAlmostEqual(
            scores["arms"]["candidate"]["cost"]["estimated_cost"], 108 / 1e6
        )
        (self.root / "free/1/a/v/result").unlink()
        partial = paired.report(self.root, self.plan)
        self.assertIsNone(partial["candidate_minus_control"]["free"])
        self.assertEqual(partial["arms"]["free"]["observed"], 11)
        self.assertNotIn("paired_success", partial["arms"]["free"])

        self.assertAlmostEqual(
            partial["arms"]["free"]["cost"]["estimated_cost"], 99 / 1e6
        )
        (self.root / "free/1/a/v/attempt").write_text('{"attempt":1}\n')
        interrupted = paired.report(self.root, self.plan)
        arm = interrupted["arms"]["free"]
        self.assertEqual(arm["attempted_without_result"], 1)
        self.assertIsNone(arm["cost"]["estimated_cost"])
        self.assertEqual(
            arm["cost"]["tokens"], partial["arms"]["free"]["cost"]["tokens"]
        )
        self.assertIsNone(interrupted["candidate_minus_control"]["free"])
        self.assertEqual(interrupted["arms"]["candidate"], scores["arms"]["candidate"])

    def test_interrupted_trial_cannot_disappear_into_an_unassigned_directory(self):
        self.populate("candidate")
        trial = self.root / "candidate/1/a/v"
        backup = self.root / "previous/candidate/1/a/v"
        backup.mkdir(parents=True)
        baseline = paired.report(self.root, self.plan)
        self.assertIsNotNone(baseline["arms"]["candidate"]["cost"]["estimated_cost"])

        for name in ("attempt", "usage"):
            with self.subTest(journal=name):
                journal = backup / name
                journal.write_text("{}\n")
                try:
                    with self.assertRaisesRegex(ValueError, "unassigned"):
                        paired.report(self.root, self.plan)
                finally:
                    journal.unlink()

        (trial / "result").unlink()
        (trial / "usage").write_text("{}\n")
        arm = paired.report(self.root, self.plan)["arms"]["candidate"]
        self.assertEqual(arm["attempted_without_result"], 1)
        self.assertIsNone(arm["cost"]["estimated_cost"])

    def test_report_checks_cost_against_attempt_and_usage_journals(self):
        self.populate("candidate")
        dest = self.root / "candidate/1/a/v"
        path = dest / "result"
        original = json.loads(path.read_text())
        tokens = original["tokens"]
        row = dict(original, request_attempts=1, usage_responses=1)
        path.write_text(json.dumps(row))
        attempt = dict(attempt=1, retry=0, final=False)
        usage = dict(attempt=1, model="local", usage=tokens)

        def report(attempts, responses):
            for name, events in (("attempt", attempts), ("usage", responses)):
                journal = dest / name
                journal.unlink(missing_ok=True)
                if events:
                    journal.write_text("".join(json.dumps(x) + "\n" for x in events))
            return paired.report(self.root, self.plan)["arms"]["candidate"]

        valid = report([attempt], [usage])
        self.assertAlmostEqual(valid["cost"]["estimated_cost"], 108 / 1e6)
        self.assertEqual(valid["cost"]["journal_mismatches"], 0)
        self.assertEqual(valid["cost"]["rows_without_request_trace"], 2 * len(self.entries))
        digest = "b" * 64
        traced = dict(row, request_trace_sha256=hashlib.sha256(digest.encode()).hexdigest())
        issued = dict(attempt, request_sha256=digest)
        answered = dict(usage, request_sha256=digest)
        path.write_text(json.dumps(traced))
        bound = report([issued], [answered])
        self.assertEqual(bound["cost"]["rows_without_request_trace"], 2 * len(self.entries) - 1)
        self.assertEqual(bound["cost"]["estimated_cost"], valid["cost"]["estimated_cost"])
        for sent, received in (
            (issued, usage),
            (attempt, answered),
            (attempt, usage),
            (issued, dict(answered, request_sha256="a" * 64)),
            (dict(issued, request_sha256=None), answered),
        ):
            bad = report([sent], [received])
            self.assertEqual(bad["cost"]["journal_mismatches"], 1)
            self.assertIsNone(bad["cost"]["estimated_cost"])
            self.assertEqual(bad["paired_success"], valid["paired_success"])
        path.write_text(json.dumps(row))
        self.assertEqual(report([issued], [answered])["cost"]["journal_mismatches"], 1)
        swapped = dict(tokens, prompt_cache_hit_tokens=2, prompt_cache_miss_tokens=1)
        for attempts, responses in (
            ([], [usage]),
            ([attempt], []),
            ([attempt, dict(attempt, attempt=2)], [usage]),
            ([dict(attempt, attempt=True)], [usage]),
            ([attempt], [dict(usage, attempt=2)]),
            ([attempt], [dict(usage, model="other")]),
            ([attempt], [dict(usage, usage=swapped)]),
            ([attempt], [dict(usage, usage=dict(tokens, completion_tokens=True))]),
        ):
            with self.subTest(attempts=attempts, responses=responses):
                arm = report(attempts, responses)
                self.assertEqual(arm["cost"]["journal_mismatches"], 1)
                self.assertIsNone(arm["cost"]["estimated_cost"])
                self.assertEqual(arm["cost"]["tokens"], valid["cost"]["tokens"])
                self.assertEqual(arm["paired_success"], valid["paired_success"])
        path.write_text(json.dumps(dict(row, request_attempts=2)))
        retried = report([attempt, dict(attempt, attempt=2)], [dict(usage, attempt=2)])
        self.assertEqual(retried["cost"]["journal_mismatches"], 0)
        self.assertEqual(retried["cost"]["unresolved_attempts"], 1)
        self.assertIsNone(retried["cost"]["estimated_cost"])
        zero = dict.fromkeys(tokens, 0)
        path.write_text(
            json.dumps(dict(row, request_attempts=0, usage_responses=0, tokens=zero))
        )
        idle = report([], [])
        self.assertEqual(idle["cost"]["journal_mismatches"], 0)
        self.assertAlmostEqual(idle["cost"]["estimated_cost"], 99 / 1e6)
        path.write_text(json.dumps(original))
        self.assertIsNone(report([attempt], [usage])["cost"]["estimated_cost"])
        # Pre-instrumentation solvers wrote only the model and usage. A
        # copied response journal can outlive its attempt file.
        legacy = dict(model="local", usage=tokens)
        for events in ([usage], [dict(legacy, request_sha256=digest)], [legacy, answered]):
            with self.subTest(events=events):
                mixed = report([], events)
                self.assertEqual(mixed["cost"]["journal_mismatches"], 1)
                self.assertIsNone(mixed["cost"]["estimated_cost"])
                self.assertEqual(mixed["cost"]["tokens"], valid["cost"]["tokens"])
                self.assertEqual(mixed["paired_success"], valid["paired_success"])
        for events in ([], [legacy]):
            restored = report([], events)
            self.assertEqual(restored["cost"]["journal_mismatches"], 0)
            self.assertEqual(restored["cost"]["estimated_cost"], valid["cost"]["estimated_cost"])
        path.unlink()
        interrupted = report([], [usage])
        self.assertEqual(interrupted["attempted_without_result"], 1)
        self.assertIsNone(interrupted["cost"]["estimated_cost"])

    def test_index_cost_and_isolation(self):
        self.plan["product"] = "indexed"
        self.plan["providers"]["indexed"] = self.plan["providers"].pop("candidate")
        self.populate("indexed")
        self.populate("state")
        report = paired.report(self.root, self.plan)
        self.assertEqual(report["track"], "persistent")
        self.assertNotIn("candidate", report["arms"])
        arm = report["arms"]["indexed"]
        self.assertEqual(arm["setup_seconds"], 24)
        self.assertEqual(
            arm["index_build"], dict(attempts=12, failures=0, ms=504, bytes=9600)
        )
        self.assertEqual(arm["charged_seconds"], 582)
        self.assertEqual(arm["charged_seconds_per_successful_pair"], 291)
        self.assertEqual(report["candidate_minus_control"]["state"]["ties"], 6)
        receipt = self.root / "indexed/1/a/v/result"
        row = json.loads(receipt.read_text())
        for change in [
            dict(setup_seconds=-1),
            dict(setup_seconds=True),
            dict(setup_seconds=float("nan")),
            dict(index_build=None),
            dict(index_build=dict(ok=True, ms=3000, size=1)),
            dict(index_build=dict(ok=False, ms=10, size=0)),
            dict(index_build=dict(ok=True, ms=10, size=9 * 1024 * 1024)),
        ]:
            receipt.write_text(json.dumps(row | change))
            with self.assertRaises(ValueError):
                paired.report(self.root, self.plan)
        receipt.write_text(
            json.dumps(
                row
                | dict(interface_ok=False, index_build=dict(ok=False, ms=10, size=0))
            )
        )
        arm = paired.report(self.root, self.plan)["arms"]["indexed"]
        self.assertEqual(arm["index_build"]["failures"], 1)
        self.assertEqual(arm["charged_seconds"], 582)

    def test_exploratory_results_do_not_yield_lift(self):
        self.plan["product"] = "augmented"
        self.plan["providers"]["augmented"] = self.plan["providers"].pop("candidate")
        self.populate("augmented")
        self.populate("free")
        report = paired.report(self.root, self.plan)
        self.assertEqual(report["track"], "exploratory")
        self.assertTrue(report["arms"]["augmented"]["available"])
        self.assertIsNone(report["candidate_minus_control"]["free"])
        self.populate("candidate")
        with self.assertRaisesRegex(ValueError, "unassigned"):
            paired.report(self.root, self.plan)

    def test_native_preparation_is_part_of_setup(self):
        for arm in ("sess", "obelisk"):
            row = dict(arm=arm, setup_seconds=7)
            for t in (None, 8, -1, True):
                with self.assertRaises(ValueError):
                    paired.validate_setup(dict(row, provider_setup_seconds=t))
            paired.validate_setup(dict(row, provider_setup_seconds=6))

    def test_report_excludes_standalone_obelisk_diagnostics(self):
        self.plan["providers"]["obelisk"] = "b" * 64
        self.populate("obelisk", provider_setup_seconds=1)
        self.populate("free")
        arms = paired.report(self.root, self.plan)["arms"]
        self.assertEqual(arms["obelisk"]["provider_setup_seconds"], 12)
        for arm in ("obelisk", "free"):
            self.assertTrue(arms[arm]["available"])
            path = self.root / arm / "1/a/v/result"
            row = json.loads(path.read_text())
            for change in (
                dict(obelisk_projection="event-kind-v1"),
                dict(obelisk_projection="text"),
                dict(obelisk_projection=None),
                dict(obelisk_skill_revision=native.OBELISK_SKILL_REV),
                dict(obelisk_skill_revision=None),
            ):
                with self.subTest(arm=arm, change=change):
                    path.write_text(json.dumps(row | change))
                    with self.assertRaisesRegex(ValueError, "mismatched trial"):
                        paired.report(self.root, self.plan)
            path.write_text(json.dumps(row))

    def test_bm25_receipts_use_the_query_hashed_for_runtime(self):
        query = native.ROOT / "execution/query.py"
        self.populate("bm25", sha256=hashlib.sha256(query.read_bytes()).hexdigest())
        self.populate("candidate")
        with patch.object(Path, "open", autospec=True, side_effect=Path.open) as opened:
            report = paired.report(self.root, self.plan)
        self.assertEqual(sum(c.args[0] == query for c in opened.call_args_list), 1)
        self.assertTrue(report["arms"]["bm25"]["available"])
        self.assertEqual(report["candidate_minus_control"]["bm25"]["wins"], 4)

        path = self.root / "bm25/1/a/v/result"
        row = json.loads(path.read_text())
        missing = row.copy()
        del missing["sha256"]
        for bad in (missing, dict(row, sha256="0" * 64), dict(row, interface_ok=1)):
            path.write_text(json.dumps(bad))
            with self.assertRaisesRegex(ValueError, "mismatched trial"):
                paired.report(self.root, self.plan)

    def test_reject_drift_and_replay(self):
        self.populate("candidate")
        path = self.root / "candidate/2/a/v/result"
        data = json.loads(path.read_text())
        for key, value in [
            ("seconds", 46),
            ("study", "other"),
            ("round", 1),
            ("view", "aw"),
            ("invalid", True),
            ("model", "other"),
            ("arm", "free"),
            ("sha256", "wrong"),
            ("protocol", "shell-v1"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                path.write_text(json.dumps(data | {key: value}))
                paired.report(self.root, self.plan)

    def test_image_resolution_and_solver_inputs_are_bound_before_use(self):
        image = "sha256:" + "2" * 64
        task = self.root / "adoption-canary" / "view"
        env = task / "environment"
        env.mkdir(parents=True)
        expected = {"/input/history.jsonl": "expected"}
        for name in ("submit.py", "paths.json"):
            (env / name).write_bytes(name.encode())
            expected[f"/input/{name}"] = hashlib.sha256(name.encode()).hexdigest()
        with tarfile.open(env / "source.tar", "w") as archive:
            for path in executable.CASES[task.parent.name].editable:
                sample = self.root / "sample"
                sample.write_bytes(path.encode())
                archive.add(sample, arcname=path)
                expected[f"/app/{path}"] = hashlib.sha256(path.encode()).hexdigest()

        for changed in (None, *expected, "/input/key.json"):
            actual = expected if changed is None else expected | {changed: "different"}
            with self.subTest(changed=changed), patch(
                "native.docker",
                side_effect=[(image + "\n").encode(), json.dumps(actual).encode()],
            ) as docker:
                if changed is None:
                    self.assertEqual(native.freeze_image(task, "expected"), image)
                else:
                    with self.assertRaisesRegex(ValueError, "image inputs differ"):
                        native.freeze_image(task, "expected")
                self.assertIn(native.task_image(task), docker.call_args_list[0].args)
                self.assertIn(image, docker.call_args.args)
                self.assertIn("--pull=never", docker.call_args.args)
                self.assertIn("--network=none", docker.call_args.args)
                self.assertIn("--read-only", docker.call_args.args)
                self.assertNotIn("expected", docker.call_args.args)

    def test_paired_cli_pins_solver_and_engineering_grader(self):
        import flash_solver

        env = self.task / "environment"
        env.mkdir()
        (env / "history.jsonl").write_text("")
        (env / "paths.json").write_text("[]")
        self.plan["model"] = flash_solver.MODEL
        self.plan["views"]["a/v"]["fixture"] = paired.fixture(self.task)
        (self.root / "study.json").write_text(json.dumps(self.plan))
        image = self.plan["images"]["a/v"]
        dest = self.root / "free/1/a/v"
        argv = [
            "flash_solver.py",
            str(self.task),
            "free",
            str(dest),
            "--study",
            str(self.root),
            "--round",
            "1",
        ]
        command = dict(name="shell", arguments=json.dumps(dict(script="true")))
        message = dict(tool_calls=[dict(id="1", function=command)])
        reply = dict(
            model=flash_solver.MODEL,
            usage=dict(
                prompt_tokens=1,
                prompt_cache_hit_tokens=0,
                prompt_cache_miss_tokens=1,
                completion_tokens=1,
            ),
            choices=[dict(message=message)],
        )
        with (
            patch("sys.argv", argv),
            patch.dict(os.environ, DEEPSEEK_API_KEY="unused"),
            patch.object(flash_solver, "request", side_effect=[reply, None]),
            patch("native.collect", return_value=b"{}"),
            patch("native.docker", return_value=b"0\n") as docker,
            patch("subprocess.run") as shell,
        ):
            shell.return_value.stdout = shell.return_value.stderr = b""
            shell.return_value.returncode = 0
            flash_solver.main()
        calls = [c.args for c in docker.call_args_list if c.args[0] == "run"]
        self.assertEqual(len(calls), 2)
        for args in calls:
            self.assertIn("--pull=never", args)
            self.assertIn(image, args)
            self.assertNotIn(native.task_image(self.task), args)
        self.assertEqual(json.loads((dest / "result").read_text())["image_id"], image)

    def test_report_requires_the_assigned_image_without_docker(self):
        self.populate("free")
        path = self.root / "free/1/a/v/result"
        row = json.loads(path.read_text())
        with patch("native.docker", side_effect=AssertionError):
            paired.report(self.root, self.plan)
            for value in (None, "sha256:" + "2" * 64):
                path.write_text(json.dumps(dict(row, image_id=value)))
                with self.assertRaisesRegex(ValueError, "mismatched trial"):
                    paired.report(self.root, self.plan)

    def test_no_tag_fallback_for_invalid_plan(self):
        for value in (
            None,
            {},
            {"a/v": "sha256:" + "0" * 64},
            dict.fromkeys(self.plan["views"], "local:tag"),
        ):
            with self.assertRaisesRegex(ValueError, "image"):
                paired.study_image(dict(self.plan, images=value), "a/v")

    def test_default_plan_keeps_the_l2_layout(self):
        self.assertNotIn("two_layer", self.plan)
        self.assertNotIn("evidence", paired.arms(self.plan))
        self.assertNotIn("two_layer", paired.report(self.root, self.plan))

    def test_only_candidate_studies_can_request_evidence(self):
        for product in ("indexed", "augmented"):
            with (
                self.subTest(product=product),
                self.assertRaisesRegex(ValueError, "candidate"),
            ):
                paired.freeze(
                    None,
                    None,
                    {},
                    1,
                    "local",
                    "high",
                    None,
                    {},
                    product=product,
                    two_layer=True,
                )

    def test_evidence_uses_the_same_frozen_candidate(self):
        module = self.root / "tool.mjs"
        module.write_text("console.log('hi')")
        self.plan["providers"]["candidate"] = paired.provider("candidate", module)
        args = (
            self.root,
            1,
            self.task,
            "evidence",
            module,
            self.root / "evidence/1/a/v",
            "local",
            "high",
        )
        with self.assertRaisesRegex(ValueError, "study"):
            paired.admit(*args)
        self.plan["two_layer"] = True
        (self.root / "study.json").write_text(json.dumps(self.plan))
        self.assertEqual(
            paired.admit(*args),
            (paired.binding(self.plan, 1), self.plan["images"]["a/v"]),
        )
        module.write_text("changed")
        with self.assertRaisesRegex(ValueError, "study"):
            paired.admit(*args)

    def test_frozen_two_layer_report_shares_candidate_with_controls(self):
        exports = self.root / "exports"
        with (
            patch("acceptance.panel", return_value=self.entries),
            patch("native.freeze_image", return_value="sha256:" + "1" * 64),
            patch("acceptance.frozen", return_value="a" * 64),
            patch("paired.fixture", return_value="fixture"),
        ):
            self.plan = paired.freeze(
                exports,
                None,
                self.plan["lineages"],
                2,
                "local",
                "high",
                [2, 1, 4],
                {},
                two_layer=True,
            )
            self.populate("candidate")
            self.populate("free")
            self.populate("evidence")
            for f, v, _ in self.entries:
                key = exports / f / v / "tests/key.json"
                key.parent.mkdir(parents=True)
                key.write_text(json.dumps({"ids": [1, 2, 3, 4, 5]}))
                for n in (1, 2):
                    path = self.root / "evidence" / str(n) / f / v / "result"
                    row = json.loads(path.read_text())
                    for name in ("common", "full", "regression", "canary"):
                        del row[name]
                    row.update(
                        evidence_ids=[1, 2, 3, 4, 5] if n == 1 else [1],
                        evidence=n == 1,
                        invalid=False,
                        calls=5,
                    )
                    path.write_text(json.dumps(row))
            with self.assertRaisesRegex(ValueError, "exports"):
                paired.report(self.root, self.plan)
            result = paired.report(self.root, self.plan, exports)
            # Changing the primary metric after runtime validation must not
            # change this study, even for the per-round observations.
            panel = paired.panel_views
            read = Path.read_bytes
            changed = json.loads(read(native.ROOT / "acceptance.json"))
            for metric in changed["metrics"]:
                metric["primary"] = metric["metric"] == "paired_strict"

            def after_admission(path):
                if admitted.called and path.name == "acceptance.json":
                    return json.dumps(changed).encode()
                return read(path)

            with (
                patch.object(paired, "panel_views", wraps=panel) as admitted,
                patch.object(Path, "read_bytes", after_admission),
            ):
                self.assertEqual(paired.report(self.root, self.plan, exports), result)
                admitted.assert_called_once()
            both = result["two_layer"]
            self.assertEqual(both["paired_success"], 2 / 3)
            self.assertEqual(
                both["paired_success"], result["arms"]["candidate"]["paired_success"]
            )
            self.assertEqual(both["joint_success"], 1 / 3)
            self.assertEqual(both["evidence_complete"], 0.5)
            self.assertNotIn("costs", both)
            self.assertNotIn("paired_success", result["arms"]["evidence"])
            self.assertEqual(result["arms"]["evidence"]["observed"], 12)
            self.assertIsNotNone(result["candidate_minus_control"]["free"])
            self.assertEqual(
                both["receipt_study"], paired.binding(self.plan, 1)["study"]
            )
            with (
                patch("paired.fixture", return_value="changed"),
                self.assertRaisesRegex(ValueError, "exports"),
            ):
                paired.report(self.root, self.plan, exports)
            for change in (
                dict(round=True),
                dict(study="b" * 64),
                dict(sha256="wrong"),
                dict(evidence=True),
            ):
                with self.subTest(change=change), self.assertRaises(ValueError):
                    path.write_text(json.dumps(row | change))
                    paired.report(self.root, self.plan, exports)
            path.write_text(json.dumps(row))
            delivery = self.root / "candidate/1/a/v/result"
            old = delivery.read_bytes()
            delivery.unlink()
            missing = paired.report(self.root, self.plan, exports)
            self.assertIsNone(missing["two_layer"])
            self.assertEqual(missing["arms"]["evidence"]["evidence_complete"], 0.5)
            self.assertIsNone(missing["candidate_minus_control"]["free"])
            delivery.write_bytes(old)
            path.unlink()
            partial = paired.report(self.root, self.plan, exports)
            self.assertIsNone(partial["two_layer"])
            self.assertEqual(partial["arms"]["candidate"], result["arms"]["candidate"])
            self.assertFalse(partial["arms"]["evidence"]["available"])

    def test_runtime_binds_handoff_submission_and_scoring_inputs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(native.ROOT / "execution", root / "execution")
            for path in native.ROOT.glob("*.py"):
                shutil.copy2(path, root)
            for name in ("loopx_session.mjs", "acceptance.json"):
                shutil.copy2(native.ROOT / name, root)
            with patch.object(native, "ROOT", root):
                before = paired.runtime()
                self.assertEqual(before, self.plan["runtime"])
                for name in (
                    "executable.py",
                    "autonomous.py",
                    "execution/query.py",
                    "execution/verify.py",
                    "execution/review_probe.py",
                    "execution/test.sh",
                    "execution/submit.py",
                    "execution/Dockerfile",
                    "acceptance.json",
                ):
                    with self.subTest(name=name):
                        path = root / name
                        original = path.read_bytes()
                        try:
                            if name == "acceptance.json":
                                spec = json.loads(original)
                                for metric in spec["metrics"]:
                                    metric["primary"] = (
                                        metric["metric"] == "paired_strict"
                                    )
                                path.write_text(json.dumps(spec))
                            else:
                                path.write_bytes(original + b"\n# revised policy\n")
                            with self.assertRaisesRegex(ValueError, "frozen study"):
                                self.admit_free()
                            with self.assertRaisesRegex(ValueError, "frozen protocol"):
                                paired.report(self.root, self.plan)
                        finally:
                            path.write_bytes(original)
                        self.assertEqual(before, paired.runtime())

    def admit_free(self):
        return paired.admit(
            self.root,
            1,
            self.task,
            "free",
            None,
            self.root / "free/1/a/v",
            "local",
            "high",
        )

    def test_admission_binds_checkout(self):
        self.assertEqual(
            self.admit_free(),
            (paired.binding(self.plan, 1), self.plan["images"]["a/v"]),
        )
        (self.task / "instruction.md").write_text("drift")
        with self.assertRaises(ValueError):
            self.admit_free()

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires public Docker export"
    )
    def test_oracle_and_bm25_boundaries(self):
        task = Path(os.environ["SESSIONBENCH_NATIVE_TASK"])
        for arm in ("bm25", "oracle"):
            out = []
            commands = iter(
                [
                    "wc -c < /input/history.jsonl; test ! -r /tests/key.json",
                    "recall test --limit 8 --chars 15"
                    if arm == "bm25"
                    else "test ! -e /usr/local/bin/recall",
                    None,
                ]
            )
            row = native.run(
                task,
                arm,
                None,
                lambda: next(commands),
                out.append,
                batch_finished=lambda: True,
            )
            self.assertEqual(out[1]["output"].strip(), "0")
            self.assertEqual([m["code"] for m in out[1:]], [0, 0])
            if arm == "bm25":
                self.assertTrue(row["interface_ok"])
                self.assertEqual(len(out[2]["output"].splitlines()), 8)
                self.assertEqual(row["recall_samples"], [0, 1])
                self.assertEqual(paired.recall_activity(row), "one_batch")
            else:
                records = json.loads(out[0]["access"].split("\n", 1)[1])
                ids = json.loads((task / "tests/key.json").read_text())["ids"]
                self.assertEqual([e["seq"] for e in records], sorted(ids))
                self.assertTrue(all(set(e) == {"text", "seq"} for e in records))

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires public Docker export"
    )
    def test_index_reused_for_queries_and_rebuilt_for_next_solver(self):
        task = Path(os.environ["SESSIONBENCH_NATIVE_TASK"])
        module = self.root / "retriever.mjs"
        module.write_text("""import {readFileSync} from 'node:fs';
const {build_index, history, index, argv} = JSON.parse(readFileSync(0, 'utf8'));
if (build_index) {
  console.log(JSON.stringify({id: crypto.randomUUID(), ids: history.slice(0,9).map(r=>r.seq)}));
} else {
  console.log(index.id, index.ids.length, argv.join('|'));
}""")
        ids = []
        for _ in range(2):
            out = []
            commands = iter(
                ["wc -c </input/history.jsonl; recall scan; recall page 2", None]
            )
            row = native.run(
                task, "indexed", module, lambda: next(commands), out.append
            )
            paired.validate_setup(row)
            self.assertTrue(row["interface_ok"])
            self.assertEqual(row["tool_calls"], 2)
            size, first, second = out[1]["output"].splitlines()
            self.assertEqual(int(size), 0)
            uid, count, arg = first.split()
            self.assertEqual((count, arg), ("9", "scan"))
            self.assertEqual(second, uid + " 9 page|2")
            ids.append(uid)
        self.assertNotEqual(*ids)

        module.write_text("console.log('not JSON')")
        commands = iter(["recall query", None])
        row = native.run(
            task, "indexed", module, lambda: next(commands), lambda _: None
        )
        paired.validate_setup(row)
        self.assertFalse(row["index_build"]["ok"])
        self.assertFalse(row["interface_ok"])
        self.assertEqual(row["tool_errors"], 1)
