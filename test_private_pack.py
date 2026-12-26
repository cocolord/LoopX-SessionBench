import json
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import bench
import build_retriever as builder
import private_pack


def write_history(folder, texts, **changes):
    with (folder / "history.jsonl").open("w") as out:
        for i, text in enumerate(texts, 1):
            print(
                json.dumps(dict(seq=i, text=text, session=str(i), kind="note")),
                file=out,
            )
    meta = json.loads((folder / "task.json").read_text())
    bench.write(folder / "task.json", dict(meta, cutoff=len(texts), **changes))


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
        write_history(folder, ["bridge inspected span " + name, "bridge paint"])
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

    def test_public_episode_under_new_names(self):
        with TemporaryDirectory() as d, patch.object(bench, "TASKS", Path(d)):
            source = self.pack / "tasks/east"
            folder = shutil.copytree(source, Path(d) / "original")
            write_history(
                folder,
                ["bridge inspected span east", "bridge paint", "test failed"],
                family="public",
            )
            for suffix, message in [
                (["test   failed"], "reused history"),
                (["test passed"], "single-event"),
                ([], "single-event"),
                (["retry", "test failed"], "single-event"),
            ]:
                with self.subTest(suffix=suffix):
                    write_history(
                        source, ["bridge inspected span east", "bridge paint", *suffix]
                    )
                    with self.assertRaisesRegex(ValueError, message):
                        private_pack.verify(self.pack)

    def test_stage_overlap_and_same_family_variants(self):
        with TemporaryDirectory() as d, patch.object(bench, "TASKS", Path(d)):
            tasks = self.pack / "tasks"
            east = ["bridge inspected span east", "bridge paint", "release held"]
            west = ["bridge inspected span west", "bridge paint", "release held"]
            write_history(tasks / "east", east)
            write_history(tasks / "west", west)
            with self.assertRaisesRegex(ValueError, "single-event"):
                private_pack.verify(self.pack)
            extra = shutil.copytree(tasks / "east", tasks / "variant")
            write_history(extra, west)
            write_history(
                tasks / "west",
                ["bridge inspected span west", "bridge rail", "gate open"],
            )
            self.assertEqual(len(private_pack.verify(self.pack)[0]), 3)

    def test_common_boilerplate_does_not_establish_reuse(self):
        self.assertFalse(private_pack.single_edit(("a", "a", "b"), ("a", "a", "c")))
        self.assertFalse(private_pack.single_edit(("a", "b"), ("a", "c")))

    def test_links(self):
        p = self.pack / "tasks/west/history.jsonl"
        p.unlink()
        p.symlink_to(self.pack / "tasks/east/history.jsonl")
        with self.assertRaises(ValueError):
            private_pack.verify(self.pack)
