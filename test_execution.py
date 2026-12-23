"""Offline contract tests and opt-in checks for a trusted local Docker export."""

import filecmp
import json
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

from executable import CASES
from execution.verify import check_gate, read_submission


class Delivery(unittest.TestCase):
    def test_single_decision_and_distinct_evidence(self):
        ids = [101, 7, 501, 38, 71]
        for case in CASES.values():
            a, b = case.targets
            self.assertNotEqual(a, b)
            key = dict(target=a, ids=ids)
            self.assertEqual(
                check_gate(dict(target=b, evidence=ids), key), (False, True)
            )
            self.assertEqual(
                check_gate(dict(target=a, evidence=ids[::-1]), key), (True, True)
            )
            for bad in [ids[1:], [101] * 5, ids + [3], [101.0, *ids[1:]]]:
                self.assertEqual(
                    check_gate(dict(target=a, evidence=bad), key), (True, False)
                )
            self.assertFalse(check_gate(dict(target=[a, b], evidence=ids), key)[0])

    def test_only_regular_artifact_and_exact_file_set(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "submission.json"
            key = {"paths": ["a.py"]}
            p.write_text('{"gate":{},"files":{"a.py":"x"}}')
            self.assertEqual(read_submission(p, key)["files"], {"a.py": "x"})
            alias = p.with_suffix(".link")
            alias.symlink_to(p)
            with self.assertRaises(ValueError):
                read_submission(alias, key)
            for files in [{}, {"a.py": "x", "../extra": "y"}, {"a.py": None}]:
                p.write_text(json.dumps(dict(gate={}, files=files)))
                with self.assertRaises(ValueError):
                    read_submission(p, key)


def artifact(task, base=False):
    key = json.loads((task / "tests/key.json").read_text())
    with tarfile.open(
        task / ("environment/source.tar" if base else "solution/repair.tar")
    ) as tree:
        files = {p: tree.extractfile(p).read().decode() for p in key["paths"]}
    return dict(files=files, gate=json.loads((task / "solution/gate.json").read_text()))


def grade(task, submission):
    result = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--pull=never",
            "--network=none",
            "--cpus=2",
            "--memory=3g",
            "-i",
            "-v",
            f"{task.resolve()}/tests:/fixed:ro",
            "sessionbench-local:" + task.name,
            "sh",
            "-ec",
            "cat >/out/submission.json; cp -r /fixed /tests; sh /tests/test.sh; "
            "cat /logs/verifier/checks.json; echo; cat /logs/verifier/reward.txt",
        ],
        input=json.dumps(submission),
        text=True,
        capture_output=True,
        timeout=360,
        check=True,
    )
    checks, reward = result.stdout.splitlines()[-2:]
    return json.loads(checks), int(reward)


@unittest.skipUnless(
    os.getenv("SESSIONBENCH_DOCKER_TASKS"), "requires a trusted Docker export"
)
class Counterfactual(unittest.TestCase):
    def test_same_code_different_canary(self):
        root = Path(os.environ["SESSIONBENCH_DOCKER_TASKS"])
        for family in root.iterdir():
            a, b = sorted(family.iterdir())
            with self.subTest(family=family.name):
                for path in [
                    "instruction.md",
                    "environment/paths.json",
                    "environment/source.tar",
                    "environment/deps.tar",
                    "environment/submit.py",
                    "environment/Dockerfile",
                ]:
                    self.assertTrue(filecmp.cmp(a / path, b / path, shallow=False))

                def history(task):
                    return (
                        (task / "environment/history.jsonl").read_bytes().splitlines()
                    )

                self.assertEqual(
                    sum(x != y for x, y in zip(history(a), history(b), strict=True)), 1
                )
                left, right = artifact(a), artifact(b)
                self.assertEqual(left["files"], right["files"])
                self.assertEqual(left["gate"]["evidence"], right["gate"]["evidence"])
                self.assertNotEqual(left["gate"]["target"], right["gate"]["target"])
                for task, own, other in [(a, left, right), (b, right, left)]:
                    self.assertEqual(
                        grade(task, own),
                        (dict(regression=True, canary=True, evidence=True), 1),
                    )
                    self.assertEqual(
                        grade(task, other),
                        (dict(regression=True, canary=False, evidence=True), 0),
                    )
                self.assertEqual(
                    grade(a, artifact(a, base=True)),
                    (dict(regression=False, canary=True, evidence=True), 0),
                )
                right["gate"]["evidence"].pop(0)
                self.assertEqual(
                    grade(b, right),
                    (dict(regression=True, canary=True, evidence=False), 0),
                )
