"""Offline checks for the published seeds, author workflow and rejected inputs."""

import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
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
    def test_repetition_across_record_boundaries(self):
        def counts(*texts):
            return bench.word_5grams([{"text": text} for text in texts])

        self.assertEqual(counts(), {"total": 0, "distinct": 0})
        self.assertEqual(counts("a b c d"), counts())
        rows = ["É b", "c d 1", "é b c", "d 1"]
        self.assertEqual(counts(*rows), {"total": 6, "distinct": 5})
        self.assertEqual(counts(*rows), counts("\n".join(rows)))
        self.assertEqual(counts(*rows[:-1], "d 2"), {"total": 6, "distinct": 6})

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

    def test_tool_length_ranks_preserve_target_order_and_break_ties_by_seq(self):
        history = [
            dict(seq=1, kind="tool_result", text="文"),
            dict(seq=2, kind="note", text="a"),
            dict(seq=3, kind="tool_result", text="ab"),
            dict(seq=4, kind="tool_result", text="z"),
        ]
        self.assertEqual(bench.tool_length_ranks(history, [3, 2, 4, 1]), [3, None, 2, 1])

    def test_longest_ranks_replace_one_row_and_keep_earlier_ties(self):
        history = [
            dict(seq=1, kind="tool_result", text="文 字"),
            dict(seq=2, kind="note", text="a long note is ignored"),
            dict(seq=3, kind="tool_result", text="a\tb"),
            dict(seq=4, kind="tool_result", text="long"),
        ]
        marks = [
            dict(seq=4, control_text="x y z"),
            dict(seq=2, control_text="note"),
            dict(seq=3, control_text="a"),
            dict(seq=1, control_text="same"),
        ]
        self.assertEqual(
            bench.longest_tool_ranks(history, marks),
            [
                dict(chars=1, control_chars=1, words=3, control_words=1),
                None,
                dict(chars=3, control_chars=3, words=2, control_words=2),
                dict(chars=2, control_chars=1, words=1, control_words=2),
            ],
        )

    def test_check_counts_matching_events_on_each_side(self):
        _, task, history, _ = bench.load(self.slug)
        for offset, earlier, later in [(None, 2, 6), (1, 3, 6), (-2, 2, 7)]:
            with self.subTest(offset=offset):
                rows = history.copy()
                if offset is not None:
                    row = rows[offset]
                    mention = " " + task["query"]
                    rows[offset] = dict(row, text=row["text"] + mention * 2)
                (self.folder / "history.jsonl").write_text(
                    "".join(json.dumps(row) + "\n" for row in rows)
                )
                with redirect_stdout(io.StringIO()) as output:
                    bench.check(self.slug)
                result = json.loads(output.getvalue())
                self.assertEqual(result["word_5grams"], bench.word_5grams(rows))
                self.assertEqual(len(result["longest_tool_ranks"]), 1)
                self.assertEqual(result["earlier_matches"], earlier)
                self.assertEqual(result["later_matches"], later)
                self.assertEqual(result["rank"], later + 1)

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
        judgment = self.folder / "judgment.json"
        gold = json.loads(judgment.read_text())
        for leak in ("name" + "@" + "example.org", gold["span"]):
            ask.write_text(original + leak)
            with self.assertRaises(ValueError):
                bench.load(self.slug)

        # Retain the single-sentence disclosure case with its original mark.
        short = "Decoder set the packet aside because its height scale was unrecognized."
        self.assertNotIn(short.casefold(), original.casefold())
        self.assertNotIn(short.casefold(), gold["control_text"].casefold())
        judgment.write_text(json.dumps(dict(gold, span=short)))
        ask.write_text(original)
        bench.load(self.slug)
        ask.write_text(original + short)
        with self.assertRaises(ValueError):
            bench.load(self.slug)

    def test_dimensions_and_overlap(self):
        path = self.folder / "task.json"
        task = json.loads(path.read_text())
        first, second = task["dimensions"]
        counts = bench.coverage([task, dict(task, dimensions=[second])])
        self.assertEqual((counts["tasks"], counts["families"]), (2, 1))
        self.assertEqual(
            counts["dimensions"][second["id"]], dict(primary=1, any_role=2)
        )
        for tags in [
            [],
            [first, first],
            [None],
            [dict(first, id="unknown")],
            [dict(first, criterion="")],
            [dict(first, criterion="https://example.org")],
            {"id": "x"},
        ]:
            bench.write(path, dict(task, dimensions=tags))
            with self.assertRaises(ValueError):
                bench.load(self.slug)

    def test_ranking_and_recent_control(self):
        rows = [
            dict(seq=i, text=t)
            for i, t in enumerate(["RED", "red green blue", "red", "blue"], 1)
        ]
        self.assertEqual(bench.bm25(rows, "red RED"), [3, 1, 2])
        self.assertEqual(bench.bm25(rows, "absent"), [])
        data = bench.compare([self.slug])
        self.assertEqual(data["summary"]["bm25"]["mrr_at_5"], 0.5)
        self.assertIsNone(data["rank_at_5"][self.slug]["recent"])
        ask, task, h, gold = bench.load(self.slug)
        with patch.object(
            bench, "load", return_value=(ask, task, h[: gold["seq"] + 1], gold)
        ):
            result = bench.compare([self.slug])
            self.assertEqual(result["rank_at_5"][self.slug]["recent"], 2)

    def test_obelisk_projection_and_partial_inventory(self):
        from obelisk_baseline import project, map_hits

        rows = [
            dict(seq=i, session=s, text="same")
            for i, s in enumerate(["../a", "b", "../a"], 1)
        ]
        counts, messages = project(self.root, rows)
        index = [dict(id=k, message_count=v) for k, v in counts.items()]
        uid = list(messages)[-1]
        hits = [
            dict(message=dict(uuid=uid, text="same"), session=dict(id=index[0]["id"]))
        ]
        self.assertEqual(map_hits(counts, messages, index, hits), [3])
        with self.assertRaises(ValueError):
            map_hits(counts, messages, index[:1], hits)
        hits[0]["message"]["text"] = "wrong"
        with self.assertRaises(ValueError):
            map_hits(counts, messages, index, hits)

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
