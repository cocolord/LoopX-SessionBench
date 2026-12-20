"""Offline checks for the published seeds, author workflow and rejected inputs."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import bench


class PublicTasks(unittest.TestCase):
    def test_each_published_task_has_discriminating_retrieval_controls(self):
        for folder in bench.TASKS.iterdir():
            with self.subTest(task=folder.name):
                _, task, history, gold = bench.load(folder.name)
                removed = bench.removed(history, gold)
                index = gold["seq"]
                self.assertTrue(bench.score(history, [index], gold))
                self.assertFalse(bench.score(removed, [index], gold))
                self.assertFalse(bench.score(history, [], gold))
                self.assertEqual(
                    bench.baseline(history, task), bench.baseline(removed, task)
                )
                self.assertEqual(
                    sum(a != b for a, b in zip(history, removed, strict=True)), 1
                )

    def test_seed_rank_and_budget(self):
        for slug, index, rank in [("harbour-reading", 38, 7), ("gallery-walk", 46, 8)]:
            _, task, history, gold = bench.load(slug)
            self.assertEqual(len(history), 153)
            self.assertEqual(len({e["session"] for e in history}), 9)
            self.assertEqual(gold["seq"], index)
            hits = bench.baseline(history, task)
            self.assertEqual(hits[rank - 1], index)
            self.assertFalse(bench.score(history, hits[:5], gold))
            for invalid in (
                [index] * 2,
                [0],
                [None],
                [True],
                [154],
                hits[:6],
                {"seq": index},
            ):
                with self.assertRaises(ValueError):
                    bench.score(history, invalid, gold)


class Authoring(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.slug = "test-task"
        self.folder = self.root / self.slug
        shutil.copytree(bench.TASKS / "harbour-reading", self.folder)
        replace = patch.object(bench, "TASKS", self.root)
        replace.start()
        self.addCleanup(replace.stop)

    def test_init_never_overwrites_or_escapes(self):
        bench.init("new-task")
        self.assertEqual(
            {f.name for f in (self.root / "new-task").iterdir()}, bench.FILES
        )
        with self.assertRaises(ValueError):
            bench.load("new-task")
        with self.assertRaises(FileExistsError):
            bench.init("new-task")
        with self.assertRaises(ValueError):
            bench.init("../bad")

    def test_views_keep_judgments_out_and_align_with_key(self):
        dest = self.root / "out"
        bench.challenge(self.slug, dest)
        key = json.loads((dest / "key.json").read_text())
        views = {
            role: json.loads((dest / f"{label}.json").read_text())
            for label, role in key.items()
        }
        self.assertEqual(set(views), {"original", "control"})
        for view in views.values():
            self.assertEqual(set(view), {"instruction", "history"})
        self.assertEqual(
            views["original"]["instruction"], views["control"]["instruction"]
        )
        self.assertIn("unrecognized", views["original"]["history"][37]["text"])
        self.assertNotIn("unrecognized", str(views["control"]))
        with self.assertRaises(FileExistsError):
            bench.challenge(self.slug, dest)

    def test_reject_changed_history_and_disclosure(self):
        path = self.folder / "history.jsonl"
        lines = path.read_text().splitlines()
        for damaged in (
            lines[:-1],
            lines[::-1],
            lines + [lines[-1]],
            [lines[0].replace('"seq": 1', '"seq": true'), *lines[1:]],
        ):
            path.write_text("\n".join(damaged))
            with self.assertRaises(ValueError):
                bench.load(self.slug)
        path.write_text("\n".join(lines))
        ask = self.folder / "instruction.md"
        original = ask.read_text()
        for leak in (
            "name" + "@" + "example.org",
            "Decoder set the packet aside because its height scale was unrecognized.",
        ):
            ask.write_text(original + leak)
            with self.assertRaises(ValueError):
                bench.load(self.slug)

    def test_reject_bad_judgments(self):
        path = self.folder / "judgment.json"
        gold = json.loads(path.read_text())
        for change in (
            {"seq": 154},
            {"seq": 37},
            {"span": "too short"},
            {"control_text": "North Pier " + gold["span"]},
            {"control_accept": gold["accept"]},
            {"raw": "unexpected"},
        ):
            bench.write(path, {**gold, **change})
            with self.assertRaises(ValueError):
                bench.load(self.slug)
        with self.assertRaises(ValueError):
            bench.unique([("a", 1), ("a", 2)])


if __name__ == "__main__":
    unittest.main()
