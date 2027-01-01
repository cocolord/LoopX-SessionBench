import json
import os
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import acceptance
import executable
import native
from test_acceptance import trial


class TwoLayers(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.entries = [("case", name, name) for name in ("a", "b")]
        self.ids = [1, 2, 3, 4, 5]
        for family, name, view in self.entries:
            key = self.root / family / name / "tests/key.json"
            key.parent.mkdir(parents=True)
            key.write_text(json.dumps({"ids": self.ids}))
            for n in (1, 2):
                # Round one only finds the evidence, round two only repairs.
                for lane in ("L1", "L2"):
                    row = dict(
                        view=view,
                        model="solver",
                        effort="high",
                        sha256="a" * 64,
                        interface_ok=True,
                        calls=1,
                        sealed_at=1,
                        seconds=n,
                        tokens=dict(
                            prompt_tokens=3,
                            prompt_cache_hit_tokens=2,
                            prompt_cache_miss_tokens=1,
                            completion_tokens=2,
                        ),
                    )
                    if lane == "L1":
                        ids = self.ids[::-1] if n == 1 else [1, 2]
                        row.update(
                            arm="evidence",
                            evidence_ids=ids,
                            evidence=n == 1,
                            invalid=False,
                        )
                    else:
                        row = (
                            trial(view, regression=n == 2, common=n == 2, full=n == 2)
                            | row
                        )
                    dest = self.root / str(n) / lane / family / name
                    dest.mkdir(parents=True)
                    (dest / "result").write_text(json.dumps(row))

    def report(self, loopx=None):
        with (
            patch.object(acceptance, "panel", return_value=self.entries),
            patch.object(acceptance, "frozen", return_value="a" * 64),
        ):
            return acceptance.evaluate(
                self.root, self.root, self.root, loopx, repeats=2, rates=[2, 1, 4]
            )

    def test_standalone_keeps_the_goal_and_limits_the_measurements(self):
        both = self.report()
        standalone = acceptance.score(
            [("case", v, trial(v)) for v in ("a", "b")], "a" * 64
        )
        self.assertEqual(standalone["measured_layers"], ["L2"])
        self.assertEqual(both["measured_layers"], ["L1", "L2"])
        self.assertEqual(
            standalone["bootstrap"]["objective"], both["bootstrap"]["objective"]
        )
        self.assertEqual(standalone["primary_metric"], both["primary_metric"])
        self.assertNotIn("joint_success", standalone)
        self.assertEqual(
            {r["metric_id"] for r in standalone["observation"]["metric_readings"]},
            {"metric.delivery", "metric.support", "metric.duration"},
        )

    def test_conjunction_never_borrows_from_another_round(self):
        report = self.report()
        self.assertEqual(report["evidence_complete"], 0.5)
        self.assertEqual(report["evidence_recall"], 0.7)
        self.assertEqual(report["paired_success"], 0.5)
        self.assertEqual(report["joint_success"], 0)
        self.assertEqual(report["pairs"], 2)
        for lane in ("L1", "L2"):
            self.assertAlmostEqual(report["costs"][lane]["estimated_cost"], 48 / 1e6)
        self.assertEqual(
            [m["id"] for m in report["bootstrap"]["metrics"] if m["primary"]],
            ["metric.delivery"],
        )

    def test_two_layer_report_rejects_unassigned_retries(self):
        before = self.report()
        for layer in ("L1", "L2"):
            dest = self.root / "1" / layer / "case/a"
            saved = dest / "interrupted"
            saved.mkdir()
            for name in ("attempt", "usage", "result"):
                with self.subTest(layer=layer, name=name):
                    extra = saved / name
                    data = (dest / "result").read_bytes() if name == "result" else b"{}"
                    extra.write_bytes(data)
                    with self.assertRaisesRegex(ValueError, "unassigned"):
                        self.report()
                    extra.unlink()
                    self.assertEqual(self.report(), before)
            (dest / "result").rename(saved / "archived")
            with self.assertRaisesRegex(ValueError, "assigned trials"):
                self.report()
            (saved / "archived").rename(dest / "result")

    def test_journals_affect_only_the_corresponding_layer_cost(self):
        dest = self.root / "1/L1/case/a"
        path = dest / "result"
        row = json.loads(path.read_text())
        usage = dict(attempt=1, model=row["model"], usage=row["tokens"])
        row.update(request_attempts=2, usage_responses=2)
        row["tokens"] = {k: 2 * v for k, v in row["tokens"].items()}
        path.write_text(json.dumps(row))
        (dest / "attempt").write_text('{"attempt":1}\n{"attempt":2}\n')
        journal = dest / "usage"
        first = json.dumps(usage) + "\n"
        journal.write_text(first + json.dumps(dict(usage, attempt=2)))
        valid = self.report()
        self.assertAlmostEqual(valid["costs"]["L1"]["estimated_cost"], 60 / 1e6)
        for broken in (first + first, first + "{", first + "null"):
            journal.write_text(broken)
            result = self.report()
            self.assertEqual(result["costs"]["L1"]["journal_mismatches"], 1)
            self.assertIsNone(result["costs"]["L1"]["estimated_cost"])
            self.assertEqual(result["costs"]["L2"], valid["costs"]["L2"])
            self.assertEqual(result["joint_success"], valid["joint_success"])

    def test_overlap_cannot_change_the_primary_score(self):
        before = self.report()
        for view in ("a", "b"):
            a, b = (self.root / f"{n}/L1/case/{view}/result" for n in (1, 2))
            left, right = a.read_bytes(), b.read_bytes()
            a.write_bytes(right)
            b.write_bytes(left)
        after = self.report()
        for report in (before, after):
            self.assertEqual(report["primary_metric"], "paired_success")
            self.assertEqual(report["primary_score"], 0.5)
            self.assertEqual(report["evidence_complete"], 0.5)
        self.assertEqual((before["joint_success"], after["joint_success"]), (0, 0.5))

    def label_rounds(self, study="b" * 64):
        for path in self.root.glob("*/*/*/*/result"):
            number = int(path.relative_to(self.root).parts[0])
            row = json.loads(path.read_text())
            path.write_text(json.dumps(dict(row, study=study, round=number)))

    def test_malformed_study_even_when_all_labels_agree(self):
        for study in ("", "b" * 63, "z" * 64, None, 1):
            self.label_rounds(study)
            with self.subTest(study=study), self.assertRaisesRegex(ValueError, "study"):
                self.report()

    def test_report_distinguishes_path_only_and_labeled_rounds(self):
        before = self.report()
        self.assertIsNone(before["receipt_study"])
        self.label_rounds()
        self.assertEqual(self.report(), dict(before, receipt_study="b" * 64))

        for lane in ("L1", "L2"):
            path = self.root / f"1/{lane}/case/a/result"
            original = json.loads(path.read_text())
            bare = {k: v for k, v in original.items() if k not in ("round", "study")}
            for labels in (
                {},
                dict(round=1),
                dict(study="b" * 64),
                dict(study=None, round=1),
                dict(study="c" * 64, round=1),
                dict(study="b" * 64, round=True),
                dict(study="b" * 64, round=2),
            ):
                with (
                    self.subTest(lane=lane, labels=labels),
                    self.assertRaises(ValueError),
                ):
                    path.write_text(json.dumps(bare | labels))
                    self.report()
            path.write_text(json.dumps(original))

    def test_moving_one_side_cannot_change_delivery_with_round_labels(self):
        self.label_rounds()
        self.assertEqual(self.report()["paired_success"], 0.5)
        a, b = (self.root / f"{n}/L2/case/a/result" for n in (1, 2))
        left, right = a.read_bytes(), b.read_bytes()
        a.write_bytes(right)
        b.write_bytes(left)
        with self.assertRaisesRegex(ValueError, "round"):
            self.report()

    def test_round_labels_do_not_make_replays_independent(self):
        self.label_rounds()
        for lane in ("L1", "L2"):
            a, b = (self.root / f"{n}/{lane}/case/a/result" for n in (1, 2))
            original = b.read_bytes()
            b.write_text(json.dumps(dict(json.loads(a.read_text()), round=2)))
            with (
                self.subTest(lane=lane),
                self.assertRaisesRegex(ValueError, "replayed"),
            ):
                self.report()
            b.write_bytes(original)

    def test_protocol_must_match_across_layers(self):
        report = self.report()
        self.assertEqual(report["protocol"], "shell-v1")
        self.assertEqual(report["outcomes"]["L1"], {"complete": 2, "incomplete": 2})
        for path in self.root.glob("*/L1/*/*/result"):
            row = json.loads(path.read_text())
            path.write_text(json.dumps(dict(row, protocol=native.PROTOCOL)))
        with self.assertRaisesRegex(ValueError, "protocol"):
            self.report()

    def test_failed_exports_cost_and_interface(self):
        path = self.root / "1/L1/case/a/result"
        row = json.loads(path.read_text())
        row.update(
            sealed_at=None,
            evidence_ids=None,
            invalid=True,
            evidence=False,
            interface_ok=False,
        )
        path.write_text(json.dumps(row))
        report = self.report()
        self.assertEqual(report["evidence_complete"], 0.25)
        self.assertFalse(report["interface_ok"])
        self.assertAlmostEqual(report["costs"]["L1"]["estimated_cost"], 48 / 1e6)

    def test_invalid_and_replayed_receipts(self):
        path = self.root / "1/L1/case/a/result"
        original = json.loads(path.read_text())
        for change in (
            dict(arm="candidate"),
            dict(evidence=False),
            dict(evidence_ids=[1] * 5),
            dict(sha256="b" * 64),
            dict(model="other"),
            dict(calls=21),
            dict(seconds=301, sealed_at=300),
            dict(tokens={}),
            dict(view="b"),
        ):
            path.write_text(json.dumps(original | change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.report()
        path.write_bytes((self.root / "2/L1/case/a/result").read_bytes())
        with self.assertRaisesRegex(ValueError, "replayed"):
            self.report()
        path.unlink()
        with self.assertRaises(ValueError):
            self.report()

    def test_new_verifier_timings_do_not_create_another_solver_attempt(self):
        path = self.root / "1/L2/case/a/result"
        row = json.loads(path.read_text())
        for n in (1, 2):
            detail = dict(
                stage="pytest", pytest_exit=1, pytest_ms=123 * n, policy_ms=None
            )
            result = self.root / str(n) / "L2/case/a/result"
            result.write_text(json.dumps(dict(row, verification=detail)))
        with self.assertRaisesRegex(ValueError, "replayed"):
            self.report()

    def test_strict_array(self):
        for raw in [
            b"[]",
            b"[true]",
            b"[1,1]",
            b"[0]",
            b"[1,2,3,4,5,6]",
            b"{}",
            b"\xff",
            b"[" * 9000,
        ]:
            self.assertIsNone(native.evidence_ids(raw))

    def test_evidence_uses_the_exported_handoff(self):
        family, case = next(iter(executable.CASES.items()))
        task = self.root / "exports" / family / "sample"
        env = task / "environment"
        env.mkdir(parents=True)
        (env / "history.jsonl").write_text("")
        (env / "paths.json").write_text('["main.py"]')
        changed = replace(case, brief="Work in /app. Follow the latest rollback order.")
        for export in (case, changed):
            (task / "instruction.md").write_text(export.instruction())
            messages = []
            with (
                patch.object(native, "start", return_value="guest"),
                patch.object(native, "attach_candidate", return_value="a" * 64),
                patch.object(native, "docker", return_value=b""),
                patch.object(native, "setup_records", return_value=[]),
                patch.object(native, "solver_records", return_value=[]),
                patch.object(native.subprocess, "run") as cleanup,
                patch.object(native, "verify_evidence", return_value={}),
            ):
                native.run(
                    task, "evidence", Path("tool"), lambda: None, messages.append
                )
            cleanup.assert_called_once()
            self.assertEqual(
                cleanup.call_args.args[0], ["docker", "rm", "-f", "guest-tool"]
            )
            self.assertEqual(messages[0]["paths"], [])
            prompt = messages[0]["instruction"]
            self.assertTrue(prompt.startswith(export.brief + "\nEvidence only."))
            self.assertNotIn("/input/submit.py", prompt)

    def test_invalid_export_stops_before_evidence_setup(self):
        case = next(iter(executable.CASES.values()))
        (self.root / "environment").mkdir()
        (self.root / "environment/history.jsonl").write_text("")
        for text in (
            "",
            case.brief,
            case.instruction() + "extra",
            replace(case, brief="  ").instruction(),
        ):
            (self.root / "instruction.md").write_text(text)
            with patch.object(native, "start") as start:
                with self.assertRaisesRegex(ValueError, "handoff"):
                    native.run(self.root, "evidence", Path("tool"), None, None)
                start.assert_not_called()

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_LOOPX"), "requires LoopX with metric composition"
    )
    def test_composed_tree(self):
        report = self.report(Path(os.environ["SESSIONBENCH_LOOPX"]))
        tree = report["tree"]
        self.assertEqual(tree["objective"], report["bootstrap"]["objective"])
        primary = next(m for m in tree["metrics"] if m["primary"])
        self.assertEqual(primary["id"], "metric.delivery")
        self.assertEqual(primary["history"][0]["value"], 0.5)
        parent = next(m for m in tree["metrics"] if m["id"] == "metric.joint")
        self.assertEqual(
            parent["composition"]["metric_ids"], ["metric.retrieval", "metric.delivery"]
        )
        self.assertEqual(parent["history"][0]["value"], 0)
        self.assertTrue(
            all(m["history"][0]["status"] == "diagnostic_only" for m in tree["metrics"])
        )

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires a public export"
    )
    def test_evidence_only_guest(self):
        task = Path(os.environ["SESSIONBENCH_NATIVE_TASK"])
        program = self.root / "retriever.mjs"
        program.write_text(
            "import { readFileSync } from 'node:fs'; readFileSync(0); console.log('example')"
        )
        commands = iter(
            [
                "test ! -r /input/history.jsonl && test ! -e /input/submit.py && test ! -e /app/loopx && recall --help && echo '[7,8]' > /out/submission.json",
                None,
            ]
        )
        msgs = []
        result = native.run(
            task, "evidence", program, lambda: next(commands), msgs.append
        )
        self.assertEqual(msgs[0]["paths"], [])
        self.assertEqual(msgs[1]["code"], 0)
        self.assertEqual(result["evidence_ids"], [7, 8])
        self.assertFalse(result["evidence"])
