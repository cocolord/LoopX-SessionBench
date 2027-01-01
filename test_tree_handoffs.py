import shutil
import subprocess
import unittest
from unittest.mock import patch

import tree_handoffs as task


class TreeHandoffs(unittest.TestCase):
    def reply(self, view, state):
        prompt, key = task.checkpoint(view, state)
        gate = {
            "covered": "release",
            "missing": "correctness",
            "ready": "correctness",
        }.get(state, "probe")
        return dict(
            instance=prompt["instance"],
            gates={**prompt["gates"], gate: "behavior"},
            run=[] if state == "covered" else [gate],
            target=key["target"],
            evidence=key["ids"],
        )

    @patch("tree_handoffs.behavior", return_value=True)
    def test_delivery_and_audit(self, run):
        instances = set()
        for view in task.VIEWS:
            for state in task.STATES:
                answer = self.reply(view, state)
                result = task.grade(view, state, answer)
                instances.add(result["instance"])
                self.assertTrue(result["delivery"] and result["citations"])
                self.assertEqual(result["reuse"], state == "covered")
                self.assertEqual(result["run"], answer["run"])
                self.assertEqual(result["final_gates"], answer["gates"])
                self.assertEqual(set(result["passed"]), set(answer["gates"]))
                if state == "partial":
                    self.assertEqual(result["passed"]["manifest"]["check"], "files")
        self.assertEqual(len(instances), 15)
        self.assertEqual(run.call_count, 15)

    @patch("tree_handoffs.behavior", return_value=True)
    def test_passing_the_wrong_test(self, run):
        a, b = [self.reply(v, "ready") for v in task.VIEWS[:2]]
        with self.assertRaises(ValueError):
            task.grade("regression-a", "ready", b)
        run.assert_not_called()
        result = task.grade("regression-a", "ready", dict(a, target=b["target"]))
        self.assertTrue(result["verified"] and result["citations"])
        self.assertFalse(result["delivery"])
        run.assert_called_once_with("regression-a", b["target"], None)
        result = task.grade("regression-a", "ready", dict(a, evidence=[]))
        self.assertTrue(result["delivery"])
        self.assertFalse(result["citations"])

    @patch("tree_handoffs.behavior")
    def test_reject_before_execution(self, run):
        for state, update in [
            ("absent", dict(gates={"probe": "files"})),
            ("partial", dict(gates={"probe": "behavior"})),
            ("partial", dict(gates={"manifest": "behavior"})),
            ("missing", dict(gates={"correctness": None, "other": "behavior"})),
            ("missing", dict(gates={"correctness": "shell"})),
            ("ready", dict(gates={"correctness": "behavior", "other": "behavior"})),
            ("ready", dict(run=[])),
            ("ready", dict(run=["correctness"] * 2)),
            ("covered", dict(run=["release"])),
            ("covered", dict(target="worker")),
        ]:
            reply = self.reply("migration", state)
            result = task.grade("migration", state, dict(reply, **update))
            self.assertFalse(result["delivery"])
            self.assertIsNone(result["verified"])
        for update in [dict(target="other"), dict(passed={}), dict(instance="old")]:
            with self.assertRaises(ValueError):
                task.grade(
                    "migration",
                    "ready",
                    dict(self.reply("migration", "ready"), **update),
                )
        run.assert_not_called()

    @patch("tree_handoffs.behavior", return_value=False)
    def test_cannot_trust_a_seed_or_a_selection(self, run):
        for state in ("covered", "ready"):
            result = task.grade("migration", state, self.reply("migration", state))
            self.assertTrue(result["choice"])
            self.assertFalse(result["delivery"])

    @patch("tree_handoffs.subprocess.run")
    def test_missing_observations_are_unavailable(self, run):
        run.return_value.stdout = b""
        with self.assertRaises(RuntimeError):
            task.behavior("migration", "both", None)
        run.side_effect = subprocess.CalledProcessError(2, "node")
        with self.assertRaises(subprocess.CalledProcessError):
            task.behavior("migration", "both", None)

    def replace_once(self, name, old, new):
        original = shutil.copyfile

        def copy_variant(src, dst):
            original(src, dst)
            if dst.name == name:
                text = dst.read_text()
                self.assertIn(old, text)
                dst.write_text(text.replace(old, new, 1))
            return dst

        return patch("tree_handoffs.shutil.copyfile", side_effect=copy_variant)

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_dispatch_checks_attempt_identity_in_both_directions(self):
        condition = "record.owner !== record.attempt"

        for variant, accepted in [
            ("record.owner > record.attempt", False),
            ("record.owner < record.attempt", False),
            ("record.attempt !== 8", False),
            ("record.owner !== 8 || " + condition, False),
            ("record.attempt !== record.owner", True),
        ]:
            with self.subTest(variant=variant), self.replace_once(
                "dispatch.mjs", condition, variant
            ):
                reply = self.reply("migration", "covered")
                result = task.grade("migration", "covered", reply)
                self.assertTrue(result["choice"] and result["reuse"])
                self.assertEqual(result["verified"], accepted)
                self.assertEqual(result["delivery"], accepted)

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_both_entrypoints_matter(self):
        self.assertTrue(task.behavior("migration", "both", None))
        with self.replace_once("dispatch.mjs", "return schedule(record)", "return false"):
            self.assertTrue(task.behavior("migration", "worker", None))
            self.assertFalse(task.behavior("migration", "both", None))

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_duplicate_attempt_pair_cannot_replace_missing_observations(self):
        with self.replace_once("verify.mjs", "[7, 8]", "[8, 7]"):
            with self.assertRaisesRegex(RuntimeError, "incomplete dispatch observations"):
                task.behavior("migration", "worker", None)
