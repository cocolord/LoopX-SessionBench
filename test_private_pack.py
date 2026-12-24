import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import bench
import build_retriever as builder
import private_pack


def example(pack):
    plan = {"checkpoint": ["east"], "final": ["west"]}
    for name in ("east", "west"):
        folder = pack / "tasks" / name
        folder.mkdir(parents=True)
        (folder / "instruction.md").write_text("Which bridge inspection applies?")
        bench.write(
            folder / "task.json",
            dict(
                family=name,
                query="bridge",
                cutoff=2,
                dimensions=[
                    dict(id="scope-binding", criterion="Check the inspected span.")
                ],
            ),
        )
        bench.write(
            folder / "judgment.json",
            dict(
                seq=1,
                span="inspected span",
                accept="use record",
                reject="retry",
                control_text="bridge still pending",
                control_accept="ask inspector",
            ),
        )
        with (folder / "history.jsonl").open("w") as f:
            for i, text in enumerate(
                ["bridge inspected span " + name, "bridge paint"], 1
            ):
                print(
                    json.dumps(dict(seq=i, kind="note", session=str(i), text=text)),
                    file=f,
                )
    bench.write(pack / "groups.json", plan)


class External(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pack = Path(tmp.name) / "pack"
        example(self.pack)

    def test_stage_and_drift(self):
        run = self.pack.parent / "run"
        builder.init(run, self.pack)
        self.assertNotIn(
            "bridge inspected span", (run / "workspace/develop.json").read_text()
        )
        self.assertEqual(
            [r["family"] for r, _, _ in builder.cases("final", self.pack)], ["west"]
        )
        file = self.pack / "tasks/east/instruction.md"
        file.write_text("Which bridge inspection is valid?")
        for pack in (None, self.pack):
            with self.assertRaisesRegex(ValueError, "changed benchmark"):
                builder.submit(run, "checkpoint", run / "workspace/retriever.mjs", pack)

    def test_overlap(self):
        for family in ("f03", "east"):
            bench.write(
                self.pack / "groups.json", dict(checkpoint=["east"], final=[family])
            )
            with self.assertRaises(ValueError):
                private_pack.verify(self.pack)

    def test_reused_history(self):
        folder = self.pack / "tasks/west"
        (folder / "history.jsonl").write_bytes(
            (folder.parent / "east/history.jsonl").read_bytes()
        )
        with self.assertRaisesRegex(ValueError, "reused history"):
            private_pack.verify(self.pack)

    def test_links(self):
        p = self.pack / "tasks/west/history.jsonl"
        p.unlink()
        p.symlink_to(self.pack / "tasks/east/history.jsonl")
        with self.assertRaises(ValueError):
            private_pack.verify(self.pack)
