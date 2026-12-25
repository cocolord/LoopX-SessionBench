import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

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

    def populate(self, arm):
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
                    protocol=native.PROTOCOL,
                    model="local",
                    effort="high",
                    tokens=dict(
                        prompt_tokens=3,
                        prompt_cache_hit_tokens=1,
                        prompt_cache_miss_tokens=2,
                        completion_tokens=1,
                    ),
                    **paired.binding(self.plan, n),
                )
                path = self.root / arm / str(n) / f / v
                path.mkdir(parents=True)
                (path / "result").write_text(json.dumps(row))

    def test_coupled_lineages_missing_arms_cost(self):
        self.populate("candidate")
        self.populate("free")
        scores = paired.report(self.root, self.plan)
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

    def test_reject_drift_and_replay(self):
        self.populate("candidate")
        path = self.root / "candidate/2/a/v/result"
        data = json.loads(path.read_text())
        for key, value in [
            ("seconds", 46),
            ("study", "other"),
            ("round", 1),
            ("view", "aw"),
            ("model", "other"),
            ("arm", "free"),
            ("sha256", "wrong"),
            ("protocol", "shell-v1"),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                path.write_text(json.dumps(data | {key: value}))
                paired.report(self.root, self.plan)

    def test_admission_binds_checkout(self):
        args = (
            self.root,
            1,
            self.task,
            "free",
            None,
            self.root / "free/1/a/v",
            "local",
            "high",
        )
        self.assertEqual(paired.admit(*args), paired.binding(self.plan, 1))
        (self.task / "instruction.md").write_text("drift")
        with self.assertRaises(ValueError):
            paired.admit(*args)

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
            row = native.run(task, arm, None, lambda: next(commands), out.append)
            self.assertEqual(out[1]["output"].strip(), "0")
            self.assertEqual([m["code"] for m in out[1:]], [0, 0])
            if arm == "bm25":
                self.assertTrue(row["interface_ok"])
                self.assertEqual(len(out[2]["output"].splitlines()), 8)
            else:
                records = json.loads(out[0]["access"].split("\n", 1)[1])
                ids = json.loads((task / "tests/key.json").read_text())["ids"]
                self.assertEqual([e["seq"] for e in records], sorted(ids))
                self.assertTrue(all(set(e) == {"text", "seq"} for e in records))
