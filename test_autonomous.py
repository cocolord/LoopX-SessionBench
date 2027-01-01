import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import acceptance
import autonomous
import build_retriever as build


class Autonomous(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.run_dir, self.work = root / "operator", root / "workspace"
        with patch.object(build, "cases", return_value=[]):
            autonomous.prepare(self.run_dir, self.work, 30)
        self.trial = autonomous.Trial(self.run_dir, self.work, 30, {})
        self.module = self.work / "retriever.mjs"
        self.first = self.module.read_bytes()

    @patch.object(build, "evaluate", return_value=({"candidate": {"valid": 2}}, []))
    def test_feedback_belongs_to_the_checkpoint_at_grading_and_reuse(self, grade):
        run = self.run_dir
        (self.work / "checkpoint.mjs").write_bytes(self.first)
        (self.work / "final.mjs").write_text("done")
        final = self.trial.collect(lambda: False)
        start, end = self.trial.events
        start = dict(start, elapsed=1)
        end = dict(end, elapsed=3)
        grade.reset_mock()
        notice = dict(
            event="feedback", elapsed=2, checkpoint_sha256=start["sha256"],
            feedback_sha256=hashlib.sha256(b'{"valid": 2}').hexdigest(),
        )
        stale = hashlib.sha256(b'{"valid": 1}').hexdigest()
        legacy = dict(event="feedback", elapsed=2)
        valid = [start, notice, end]
        invalid = [
            [start, dict(notice, checkpoint_sha256=stale), end],
            [start, dict(notice, feedback_sha256=stale), end],
            [start, dict(legacy, feedback_sha256=stale), end],
            [start, legacy, end],
            [start, notice, notice, end],
            [start, notice, end, dict(event="timeout")],
            [dict(event="no_final"), start, end],
            [dict(notice, elapsed=0), start, end],
            [start, end, dict(notice, elapsed=4)],
            [start, dict(notice, elapsed=0), end],
            [start, dict(notice, elapsed=4), end],
        ]
        journal = run / "events.jsonl"

        def write(rows):
            journal.write_text("\n".join(map(json.dumps, rows)))

        for rows in invalid:
            write(rows)
            with self.assertRaises(ValueError):
                build.submit(run, "final", final, autonomous=True)
            grade.assert_not_called()
            self.assertFalse((run / "final").exists())
        write(valid)
        build.submit(run, "final", final, autonomous=True)
        for rows in invalid + [[start, end]]:
            write(rows)
            with self.assertRaises(ValueError):
                acceptance.frozen(run)
        write(valid)
        checkpoint = run / "checkpoint/results.json"
        original = checkpoint.read_bytes()
        packet = json.loads(original)
        packet["scores"]["candidate"]["valid"] = 1
        checkpoint.write_text(json.dumps(packet))
        with self.assertRaises(ValueError):
            acceptance.frozen(run)
        checkpoint.write_bytes(original)
        self.assertEqual(acceptance.frozen(run), end["sha256"])

    @patch.object(build, "evaluate", return_value=({}, {}))
    def test_reuse_cannot_lose_capture_files_or_swap_an_unpublished_build(self, grade):
        run = self.run_dir
        (self.work / "checkpoint.mjs").write_bytes(self.first)
        (self.work / "final.mjs").write_text("done")
        final = self.trial.collect(lambda: False)
        build.submit(run, "final", final, autonomous=True)
        self.assertEqual(acceptance.frozen(run), self.trial.events[-1]["sha256"])
        checkpoint = run / "checkpoint/submission.mjs"
        checkpoint.write_bytes(b"unrelated")
        with self.assertRaises(ValueError):
            acceptance.frozen(run)
        checkpoint.write_bytes(self.first)
        (run / "events.jsonl").unlink()
        (run / "started.json").unlink()
        with self.assertRaises(ValueError):
            acceptance.frozen(run)

    @patch.object(build, "evaluate", return_value=({"candidate": {"x": 1}}, []))
    def test_late_rename_and_legacy_feedback(self, grade):
        run, work = self.run_dir.parent / "run", self.work.parent / "writer"
        with patch.object(build, "cases", return_value=[]):
            autonomous.prepare(run, work, 30, fixed_window=True)
        trial = autonomous.Trial(run, work, 30, dict(fixed_window=True))
        (work / "checkpoint.mjs").write_bytes(self.first)
        (work / "candidate.mjs").write_text("done")
        final = trial.collect(lambda: False)
        start, save, seal = trial.events
        feedback = dict(event="feedback", elapsed=31)
        bound = dict(
            feedback, checkpoint_sha256=start["sha256"],
            feedback_sha256=hashlib.sha256(b'{"x": 1}').hexdigest(),
        )

        def journal(event):
            rows = [start, save, event, dict(seal, elapsed=32)]
            (run / "events.jsonl").write_text("\n".join(map(json.dumps, rows)))

        journal(bound)
        build.submit(run, "final", final, autonomous=True)
        self.assertEqual(acceptance.frozen(run), seal["sha256"])
        receipt = run / "final/results.json"
        packet = json.loads(receipt.read_text())
        # A modern journal cannot be downgraded by dropping receipt fields.
        packet["operator_capture"].pop("start_sha256")
        receipt.write_text(json.dumps(packet))
        with self.assertRaises(ValueError):
            acceptance.frozen(run)
        seal.pop("start_sha256")
        journal(bound)
        self.assertEqual(acceptance.frozen(run), seal["sha256"])
        packet.pop("operator_capture")
        receipt.write_text(json.dumps(packet))
        journal(feedback)
        self.assertEqual(acceptance.frozen(run), seal["sha256"])
        journal(dict(feedback, checkpoint_sha256=start["sha256"]))
        with self.assertRaises(ValueError):
            acceptance.frozen(run)

    @patch.object(build, "evaluate", return_value=({}, []))
    def test_start_record_stays_with_its_final(self, grade):
        for fixed in (False, True):
            with self.subTest(fixed=fixed), TemporaryDirectory() as tmp:
                run, work = Path(tmp) / "run", Path(tmp) / "work"
                with patch.object(build, "cases", return_value=[]):
                    autonomous.prepare(run, work, 30, fixed_window=fixed)
                trial = autonomous.Trial(run, work, 30, dict(fixed_window=fixed, arm="turn"))
                start = run / "started.json"
                original = start.read_bytes()
                meta = json.loads(original)
                # Change the operator file before collection. The seal must
                # identify what the clock started with, even without a checkpoint.
                other = dict(meta, settings=dict(meta["settings"], arm="plain"))
                start.write_text(json.dumps(other))
                (work / ("candidate.mjs" if fixed else "final.mjs")).write_bytes(self.first)
                final = trial.collect(lambda: False)
                grade.reset_mock()
                with self.assertRaises(ValueError):
                    build.submit(run, "final", final, autonomous=True)
                grade.assert_not_called()
                start.write_bytes(original)
                log = run / "events.jsonl"
                events = log.read_bytes()
                seal = trial.events[-1].copy()
                seal.pop("start_sha256")
                log.write_text("\n".join(map(json.dumps, [*trial.events[:-1], seal])))
                with self.assertRaises(ValueError):
                    build.submit(run, "final", final, autonomous=True)
                grade.assert_not_called()

                log.write_bytes(events)
                build.submit(run, "final", final, autonomous=True)
                receipt = json.loads((run / "final/results.json").read_bytes())
                self.assertEqual(
                    receipt["operator_capture"]["start_sha256"],
                    hashlib.sha256(original).hexdigest(),
                )
                for change in (other, dict(meta, seconds=31), dict(meta, brief="a" * 64)):
                    start.write_text(json.dumps(change))
                    with self.assertRaises(ValueError):
                        acceptance.frozen(run)
                # An internally consistent replacement journal still has
                # to agree with the receipt kept by the operator.
                seal["start_sha256"] = hashlib.sha256(start.read_bytes()).hexdigest()
                log.write_text("\n".join(map(json.dumps, [*trial.events[:-1], seal])))
                with self.assertRaises(ValueError):
                    acceptance.frozen(run)
                start.write_bytes(original)
                log.write_bytes(events)
                self.assertEqual(acceptance.frozen(run), receipt["sha256"])

    def test_final_only_and_seal(self):
        (self.work / "final.mjs").write_bytes(self.first)
        final = self.trial.collect(lambda: False)
        (self.work / "final.mjs").write_text("other")
        self.assertEqual(final.read_bytes(), self.first)
        with patch.object(build, "evaluate", return_value=({}, {})) as grade:
            build.submit(self.run_dir, "final", final, autonomous=True)
            self.assertIsNone(grade.call_args.args[2])
            with self.assertRaises(ValueError):
                build.submit(self.run_dir, "final", final, autonomous=True)
        with self.assertRaises(FileExistsError):
            autonomous.Trial(self.run_dir, self.work, 30, {})

    @patch.object(build, "evaluate", return_value=({}, {}))
    def test_replay_requires_the_captured_checkpoint(self, grade):
        # Same aggregate, different module. The exchanged pair is internally
        # consistent, but only the original module belongs to this trial.
        for fixed in (False, True):
            with self.subTest(fixed=fixed), TemporaryDirectory() as tmp:
                run, work = Path(tmp) / "run", Path(tmp) / "work"
                with patch.object(build, "cases", return_value=[]):
                    autonomous.prepare(run, work, 30, fixed_window=fixed)
                trial = autonomous.Trial(run, work, 30, dict(fixed_window=fixed))
                (work / "checkpoint.mjs").write_bytes(self.first)
                (work / ("candidate.mjs" if fixed else "final.mjs")).write_text("last")
                final = trial.collect(lambda: False)
                folder = run / "checkpoint"
                receipt = folder / "results.json"
                artifact = folder / "submission.mjs"
                original = receipt.read_bytes()
                swapped = json.loads(original)
                swapped["sha256"] = hashlib.sha256(b"other").hexdigest()
                grade.reset_mock()

                def reject():
                    with self.assertRaises(ValueError):
                        build.submit(run, "final", final, autonomous=True)
                    grade.assert_not_called()
                    self.assertFalse((run / "final/results.json").exists())

                final.write_text("not the captured final")
                reject()
                final.write_text("last")
                receipt.unlink()
                reject()
                receipt.write_text(json.dumps(swapped))
                artifact.write_bytes(b"other")
                reject()
                artifact.write_bytes(self.first)
                receipt.write_bytes(original)
                events = run / "events.jsonl"
                journal = events.read_bytes()
                line = journal.splitlines(keepends=True)[0]
                events.write_bytes(journal[len(line) :])
                reject()
                events.write_bytes(line + journal)
                reject()
                events.write_bytes(journal)
                build.submit(run, "final", final, autonomous=True)
                self.assertEqual(
                    grade.call_args.args[1:3], ("last", self.first.decode())
                )

    @patch.object(build, "evaluate", return_value=({}, {}))
    def test_capture_order_and_deadline_before_grading_and_reuse(self, grade):
        for fixed in (False, True):
            with self.subTest(fixed=fixed), TemporaryDirectory() as tmp:
                run, work = Path(tmp) / "run", Path(tmp) / "work"
                with patch.object(build, "cases", return_value=[]):
                    autonomous.prepare(run, work, 30, fixed_window=fixed)
                trial = autonomous.Trial(run, work, 30, dict(fixed_window=fixed))
                (work / "checkpoint.mjs").write_bytes(self.first)
                (work / ("candidate.mjs" if fixed else "final.mjs")).write_text("last")
                final = trial.collect(lambda: False)
                grade.reset_mock()
                events = run / "events.jsonl"
                first, save, *seal = trial.events
                first = dict(first, elapsed=28)
                save = dict(save, elapsed=29)
                if fixed:
                    # Sealing a timely save can finish after the window.
                    seal = [dict(seal[0], elapsed=31)]
                valid = [save, dict(first, elapsed=29.5), *seal] if fixed else [first, save]
                invalid = [
                    [first, dict(save, elapsed=30), *seal],
                    [dict(first, elapsed=30), save, *seal],
                    [first, dict(save, elapsed=27), *seal],
                    [save, *seal, first],
                ]

                if fixed:
                    # The checkpoint alone reaches the cutoff after a timely save.
                    invalid.append([save, dict(first, elapsed=30), *seal])

                def write(rows):
                    events.write_text("\n".join(map(json.dumps, rows)))

                for rows in invalid:
                    write(rows)
                    with self.assertRaises(ValueError):
                        build.submit(run, "final", final, autonomous=True)
                    grade.assert_not_called()
                    self.assertFalse((run / "final").exists())
                write(valid)
                build.submit(run, "final", final, autonomous=True)
                for rows in invalid:
                    write(rows)
                    with self.assertRaises(ValueError):
                        acceptance.frozen(run)
                write(valid)
                self.assertEqual(acceptance.frozen(run), save["sha256"])

    @patch.object(build, "evaluate", return_value=({}, {}))
    def test_partial_capture_records_cannot_be_treated_as_manual(self, grade):
        run = self.run_dir
        (self.work / "checkpoint.mjs").write_bytes(self.first)
        (self.work / "final.mjs").write_text("last")
        final = self.trial.collect(lambda: False)
        grade.reset_mock()
        for name in ("started.json", "events.jsonl"):
            path = run / name
            original = path.read_bytes()
            path.unlink()
            # The manual command does not pass the autonomous flag.
            with self.assertRaises(ValueError):
                build.submit(run, "final", final)
            grade.assert_not_called()
            self.assertFalse((run / "final").exists())
            path.write_bytes(original)
        build.submit(run, "final", final, autonomous=True)
        for name in ("started.json", "events.jsonl"):
            path = run / name
            original = path.read_bytes()
            path.unlink()
            with self.assertRaises(ValueError):
                acceptance.frozen(run)
            path.write_bytes(original)
        self.assertEqual(acceptance.frozen(run), hashlib.sha256(b"last").hexdigest())

    @patch.object(build, "evaluate", return_value=({}, {}))
    def test_omitted_checkpoint_cannot_be_supplied_after_collection(self, grade):
        (self.work / "final.mjs").write_bytes(self.first)
        final = self.trial.collect(lambda: False)
        folder = self.run_dir / "checkpoint"
        folder.mkdir()
        (folder / "submission.mjs").write_bytes(self.first)
        (folder / "results.json").write_text(
            json.dumps(
                dict(stage="checkpoint", sha256=hashlib.sha256(self.first).hexdigest())
            )
        )
        with self.assertRaises(ValueError):
            build.submit(self.run_dir, "final", final, autonomous=True)
        grade.assert_not_called()

    def test_no_late_final_or_fallback(self):
        (self.work / "final.mjs").write_bytes(self.first)
        (self.work / "budget.json").write_text('{"deadline":9999999999999}')
        with patch("time.monotonic", return_value=self.trial.end):
            self.assertIsNone(self.trial.collect(lambda: True))
        self.assertEqual(self.trial.events[-1]["event"], "timeout")
        self.assertFalse((self.run_dir / "final.mjs").exists())

    def test_fixed_window_records_when_the_operator_read_the_save(self):
        run, work = self.run_dir.parent / "saves", self.work.parent / "writer"
        with patch.object(build, "cases", return_value=[]):
            autonomous.prepare(run, work, 30, fixed_window=True)
        # Start on the same controlled clock as the read and seal. A real
        # fractional origin can round the elapsed time in either direction.
        with patch("autonomous.time.monotonic", return_value=100.0):
            trial = autonomous.Trial(run, work, 30, dict(fixed_window=True))
        (work / "candidate.mjs").write_bytes(self.first)
        # The read completes in time. Persistence crosses the deadline.
        clock = [trial.end - 0.25]
        original = Path.open

        def slow_open(path, *args, **kwargs):
            if path.parent == run / "candidates":
                clock[0] = trial.end + 1
            return original(path, *args, **kwargs)

        with (
            patch("autonomous.time.monotonic", side_effect=lambda: clock[0]),
            patch.object(Path, "open", slow_open),
        ):
            final = trial.collect(lambda: False)
        self.assertEqual(final.read_bytes(), self.first)
        self.assertEqual(trial.events[-1]["elapsed"], 31)
        with patch.object(build, "evaluate", return_value=({}, [])):
            receipt = build.submit(run, "final", final, autonomous=True)
        self.assertEqual(acceptance.frozen(run), receipt["sha256"])
        self.assertEqual(trial.events[0]["elapsed"], 29.75)

    def test_invalid_snapshot(self):
        file = self.work / "final.mjs"
        file.symlink_to(self.module)
        with self.assertRaises(OSError):
            self.trial.capture("final")
        file.unlink()
        for data in (b"", b"x" * 64001, b"\0"):
            file.write_bytes(data)
            with self.assertRaises(ValueError):
                self.trial.capture("final")

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_one_feedback_then_replay(self):
        command = ["node", "submit.mjs"]
        stop = self.trial.end
        with patch.object(
            build,
            "evaluate",
            return_value=({"candidate": {"valid": 2}, "secret": 3}, ["key"]),
        ) as grade:
            with subprocess.Popen(
                command + ["checkpoint"], cwd=self.work, stdout=subprocess.PIPE
            ) as agent:

                def running():
                    if agent.poll() is None:
                        return True
                    self.assertEqual(agent.returncode, 0)
                    self.module.write_text("second")
                    subprocess.check_call(
                        command + ["final"], cwd=self.work, stdout=subprocess.DEVNULL
                    )
                    return False

                final = self.trial.collect(running)
            self.assertEqual(self.trial.end, stop)
            self.assertEqual(
                json.loads((self.work / "feedback.json").read_text()), {"valid": 2}
            )
            self.assertEqual(
                [r["event"] for r in self.trial.events],
                ["checkpoint", "feedback", "final"],
            )
            feedback = self.trial.events[1]
            body = (self.work / "feedback.json").read_bytes()
            self.assertEqual(body, b'{"valid": 2}')
            self.assertEqual(
                feedback["feedback_sha256"], hashlib.sha256(body).hexdigest()
            )
            self.assertEqual(
                feedback["checkpoint_sha256"], hashlib.sha256(self.first).hexdigest()
            )
            self.assertEqual(
                json.loads((self.run_dir / "events.jsonl").read_text().splitlines()[1]),
                feedback,
            )
            for stage in ("checkpoint", "final"):
                self.assertNotEqual(
                    subprocess.run(
                        command + [stage], cwd=self.work, capture_output=True, timeout=3
                    ).returncode,
                    0,
                )
            build.submit(self.run_dir, "final", final, autonomous=True)
            self.assertEqual(grade.call_args.args[1:3], ("second", self.first.decode()))
            self.assertEqual(grade.call_count, 2)

    def test_late_feedback_cannot_extend_clock(self):
        (self.work / "checkpoint.mjs").write_bytes(self.first)

        def delayed(*args):
            self.trial.end = 0
            return {"scores": {"candidate": {"valid": 1}}}

        with patch.object(build, "submit", side_effect=delayed):
            self.assertIsNone(self.trial.collect(lambda: True))
        self.assertFalse((self.work / "feedback.json").exists())
        self.assertFalse((self.run_dir / "final.mjs").exists())

    def test_feedback_write_crossing_cutoff_preserves_last_save(self):
        run, work = self.run_dir.parent / "operator2", self.work.parent / "writer"
        with patch.object(build, "cases", return_value=[]):
            autonomous.prepare(run, work, 30, fixed_window=True)
        trial = autonomous.Trial(run, work, 30, dict(fixed_window=True))
        (work / "checkpoint.mjs").write_bytes(self.first)
        (work / "candidate.mjs").write_bytes(b"newer")
        original = Path.open
        clock = [trial.end - 0.25]

        def slow_open(path, *args, **kwargs):
            if path == work / ".feedback":
                clock[0] = trial.end
            return original(path, *args, **kwargs)

        # The grade is ready in time. Staging its bytes uses the remaining time.
        with (
            patch.object(build, "evaluate", return_value=({"candidate": {}}, {})),
            patch("autonomous.time.monotonic", side_effect=lambda: clock[0]),
            patch.object(Path, "open", slow_open),
        ):
            polls = iter(range(50))
            final = trial.collect(lambda: next(polls, None) is not None)

        self.assertEqual(final.read_bytes(), b"newer")
        self.assertFalse((work / "feedback.json").exists())
        self.assertFalse((work / ".feedback").exists())
        self.assertEqual(
            [r["event"] for r in trial.events],
            ["checkpoint", "candidate", "final"],
        )

    def test_final_during_grading(self):
        (self.work / "checkpoint.mjs").write_bytes(self.first)
        (self.work / "final.mjs").write_text("frozen")
        with patch.object(build, "evaluate", return_value=({"candidate": {}}, {})):
            self.assertEqual(self.trial.collect(lambda: False).read_text(), "frozen")
        self.assertFalse((self.work / "feedback.json").exists())
        self.assertEqual(
            [r["event"] for r in self.trial.events], ["checkpoint", "final"]
        )

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_replace_until_operator_cutoff(self):
        work, run = self.work.parent / "w", self.run_dir.parent / "r"
        with patch.object(build, "cases", return_value=[]):
            autonomous.prepare(run, work, 30, fixed_window=True)
        trial = autonomous.Trial(run, work, 30, dict(fixed_window=True))
        cmd = ["node", "submit.mjs"]
        self.assertNotIn("submit.mjs final", (work / "instruction.md").read_text())
        self.assertNotEqual(
            subprocess.run(cmd + ["final"], cwd=work, capture_output=True).returncode, 0
        )
        versions = iter(["one", "two", "late"])

        def running():
            version = next(versions)
            (work / "retriever.mjs").write_text(version)
            subprocess.run(cmd + ["save"], cwd=work, capture_output=True, check=True)
            if version == "late":
                trial.end = 0
            return True

        final = trial.collect(running)
        self.assertEqual(final.read_text(), "two")
        self.assertEqual(
            [r["event"] for r in trial.events], ["candidate", "candidate", "final"]
        )
        self.assertEqual(len(list((run / "candidates").iterdir())), 2)
        self.assertFalse((work / "feedback.json").exists())
