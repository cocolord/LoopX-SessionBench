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
                target = [item["seq"] for item in bench.evidence(gold)]
                self.assertTrue(bench.score(history, target, gold))
                for i, link in enumerate(bench.evidence(gold)):
                    self.assertFalse(
                        bench.score(history, target[:i] + target[i + 1 :], gold)
                    )
                    self.assertFalse(
                        bench.score(bench.removed(history, link), target, gold)
                    )
                self.assertFalse(bench.score(removed, [index], gold))
                self.assertFalse(bench.score(history, [], gold))
                self.assertEqual(
                    bench.baseline(history, task), bench.baseline(removed, task)
                )
                self.assertEqual(
                    sum(a != b for a, b in zip(history, removed, strict=True)), 1
                )

    def test_chain_size_counts_tools_after_latest_mark_in_history_order(self):
        def mark(i):
            return dict(seq=i, span=f"reading {i}", control_text="reading unknown")

        for total, latest, expected in [(100, 50, True), (100, 51, False), (99, 49, False)]:
            with self.subTest(total=total, latest=latest):
                history = [
                    dict(seq=i, session="s", kind="tool_result", text=f"reading {i}")
                    for i in range(1, total + 1)
                ]
                history.append(dict(seq=total + 1, session="s", kind="handoff", text="next"))
                gold = dict(mark(10), links=[mark(latest), mark(20)])
                sample = ("ask", dict(query="reading"), history, gold)
                with patch.object(bench, "load", return_value=sample), patch("builtins.print") as log:
                    bench.check("example")
                result = json.loads(log.call_args.args[0])
                self.assertEqual(result["chain_tools_after"], total - latest)
                self.assertEqual(result["chain_pilot_size"], expected)
                self.assertEqual(result["pilot_size"], total >= 100)

    def test_evidence_session_positions_follow_marks_and_reuse_session_ids(self):
        history = [
            dict(seq=i, session=session, kind=kind, text=f"reading {i}")
            for i, (session, kind) in enumerate(
                [("z", "request"), ("b", "tool_result"), ("a", "tool_result"),
                 ("b", "tool_result"), ("z", "handoff")], 1
            )
        ]

        def mark(i):
            return dict(seq=i, span=f"reading {i}", control_text="reading unknown")

        gold = dict(mark(4), links=[mark(2), mark(3)])
        sample = ("ask", dict(query="reading"), history, gold)
        with patch.object(bench, "load", return_value=sample), patch("builtins.print") as log:
            bench.check("example")
        result = json.loads(log.call_args.args[0])
        self.assertEqual(result["sessions"], 3)
        self.assertEqual(result["evidence_session_positions"], [2, 2, 3])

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


class EvidenceSpans(unittest.TestCase):
    def load_span(
        self, span, text, other="route pending", *,
        separator="\n", ending="\n", ensure_ascii=False,
    ):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "route"
            folder.mkdir()
            (folder / "instruction.md").write_text("Which route is open?")
            task = dict(
                family="route",
                query="route",
                cutoff=2,
                dimensions=[dict(id="scope-binding", criterion="Use the open route.")],
            )
            bench.write(folder / "task.json", task)
            rows = [
                dict(seq=1, session="a", kind="note", text=other),
                dict(seq=2, session="b", kind="tool_result", text="route " + text),
            ]
            history = separator.join(
                json.dumps(row, ensure_ascii=ensure_ascii) for row in rows
            )
            (folder / "history.jsonl").write_bytes((history + ending).encode("utf-8"))
            gold = dict(
                seq=2, span=span, accept="Proceed.", reject="Cancel.",
                control_text="route unknown", control_accept="Check the map.",
            )
            bench.write(folder / "judgment.json", gold)
            return bench.load(folder.name, root=folder.parent)

    def test_escaped_unicode_round_trips_in_both_reader_views(self):
        span = "north gate open"
        other = r"route 🚦 \ud800"
        ask, _, history, gold = self.load_span(span, span, other, ensure_ascii=True)
        for mark in (None, gold):
            packet = bench.encoded(bench.reader_view(ask, history, mark))
            self.assertEqual(json.loads(packet)["history"][0]["text"], other)

    def test_unpaired_surrogates_fail_during_load(self):
        span = "north gate open"
        for suffix in ("\ud800", "\udfff", "\udc00\ud800"):
            with self.subTest(suffix=suffix):
                with self.assertRaisesRegex(ValueError, "unpaired surrogate in text"):
                    self.load_span(span, span, "route " + suffix, ensure_ascii=True)

    def test_unpaired_surrogates_in_other_record_fields(self):
        dimension = dict(id="scope-binding", criterion="use \udfff")
        for row, field in (
            (dict(session="s\ud800"), "session"),
            (dict(control_text="route \udc00"), "control_text"),
            (dict(dimensions=[dimension]), "criterion"),
        ):
            with self.subTest(field=field):
                error = f"unpaired surrogate in {field}"
                with self.assertRaisesRegex(ValueError, error):
                    bench.record(json.dumps(row), row.keys())

    def test_unicode_separators_inside_evidence_are_verbatim(self):
        span = "north\u2028gate\u2029is\u0085open"
        for separator, ending in [("\n", "\n"), ("\r\n", "\r\n"), ("\n", "")]:
            with self.subTest(separator=separator, ending=ending):
                _, _, history, gold = self.load_span(
                    span, span, separator=separator, ending=ending
                )
                self.assertEqual(history[1]["text"], "route " + span)
                self.assertTrue(bench.score(history, [2], gold))

    def test_history_requires_one_object_per_physical_line(self):
        span = "north gate open"
        for separator, ending in [
            ("\u2028", "\n"), ("\u2029", "\n"), ("\u0085", "\n"),
            ("\n\n", "\n"), ("\n", "\n\n"),
        ]:
            with self.subTest(separator=separator, ending=ending):
                with self.assertRaises(json.JSONDecodeError):
                    self.load_span(span, span, separator=separator, ending=ending)

    def test_minimum_length_uses_verbatim_characters(self):
        _, _, history, gold = self.load_span("Straße 420", "Straße 420")
        self.assertEqual(gold["span"], "Straße 420")
        self.assertTrue(bench.score(history, [2], gold))
        self.assertFalse(bench.score(bench.removed(history, gold), [2], gold))
        with self.assertRaisesRegex(ValueError, "verbatim span"):
            self.load_span("Straße 42", "Straße 420")
        with self.assertRaisesRegex(ValueError, "verbatim span"):
            self.load_span("STRASSE 420", "Straße 420")

    def test_uniqueness_includes_overlapping_and_folded_matches(self):
        span = "north/north"
        self.load_span(span, "north/north/nort")
        for suffix in ("/north", "/NORTH", " north/north"):
            with self.subTest(suffix=suffix):
                with self.assertRaisesRegex(ValueError, "ambiguous span"):
                    self.load_span(span, span + suffix)
        with self.assertRaisesRegex(ValueError, "ambiguous span"):
            self.load_span(span, span, other="route NORTH/NORTH")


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
                self.assertEqual(len(result["longest_tool_ranks"]), 4)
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
        _, _, history, gold = bench.load(self.slug)
        self.assertEqual(views["original"]["history"], history)
        self.assertEqual(views["control"]["history"], bench.removed(history, gold))
        self.assertNotIn(gold["span"], views["control"]["history"][gold["seq"] - 1]["text"])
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
        short = "Live dispatch tickets gold=Q17 gray=Q71."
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
        self.assertEqual(data["summary"]["bm25"]["mrr_at_5"], 0.0)
        self.assertIsNone(data["rank_at_5"][self.slug]["recent"])
        ask, task, h, gold = bench.load(self.slug)
        # Isolate single-mark scoring from the published multi-hop task.
        gold = {k: v for k, v in gold.items() if k != "links"}
        with patch.object(bench, "load", return_value=(ask, task, h, gold)), patch.object(
            bench, "bm25", return_value=[1, gold["seq"]]
        ):
            report = bench.compare([self.slug])
            self.assertEqual(report["summary"]["bm25"]["mrr_at_5"], 0.5)
        with patch.object(
            bench, "load", return_value=(ask, task, h[: gold["seq"] + 1], gold)
        ):
            result = bench.compare([self.slug])
            self.assertEqual(result["rank_at_5"][self.slug]["recent"], 2)

    def test_obelisk_query_batch(self):
        from obelisk_baseline import project, search_many
        from types import SimpleNamespace

        rows = [dict(seq=1, session="a", text="one")]
        counts, messages = project(self.root, rows)
        sid = next(iter(counts))
        hit = dict(session=dict(id=sid), message=dict(uuid=next(iter(messages)), text="one"))
        index = [dict(id=sid, message_count=1)]
        outputs = ["0.5.0", '{"ok":true}', json.dumps(index), "[]", json.dumps([hit]), "[]"]
        with patch("obelisk_baseline.subprocess.run") as run:
            run.side_effect = [SimpleNamespace(stdout=x) for x in outputs]
            queries = ["none", "one", "none"]
            self.assertEqual(search_many(self.folder, rows, queries), [[], [1], []])
            calls = [c.args[0][1:] for c in run.call_args_list]
            self.assertEqual(calls[:3], [["--version"], ["--build"], ["--query", "inventory.js"]])
            self.assertEqual(calls[3:], [
                ["--search", q, "--limit", "5", "--context-limit", "0"] for q in queries
            ])
            run.reset_mock()
            with self.assertRaises(ValueError):
                search_many(self.folder, rows, ["one", "--build"])
            run.assert_not_called()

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
        with self.assertRaises(ValueError):
            map_hits(counts, messages, index + index[:1], hits)
        hits[0]["message"]["text"] = "wrong"
        with self.assertRaises(ValueError):
            map_hits(counts, messages, index, hits)

    def test_chain_rank_controls_and_invalid_links(self):
        _, _, h, gold = bench.load(self.slug)
        path = self.folder / "judgment.json"
        ref = h[0]
        link = dict(
            seq=1,
            span=ref["text"],
            control_text=ref["text"][:24] + " inspection pending",
            control_accept="Recover the missing ledger.",
        )
        if "North Pier" in ref["text"] and "North Pier" not in link["control_text"]:
            link["control_text"] += " North Pier"
        bench.write(path, dict(gold, links=[link]))
        _, _, _, chain = bench.load(self.slug)
        self.assertFalse(bench.score(h, [38], chain))
        self.assertTrue(bench.score(h, [1, 38], chain))
        with patch.object(bench, "bm25", return_value=[1, 3, 38]):
            report = bench.compare([self.slug])
        self.assertEqual(report["rank_at_5"][self.slug]["bm25"], 3)
        self.assertEqual(report["links_at_5"][self.slug]["bm25"], 2)
        dest = self.root / "paired"
        bench.challenge(self.slug, dest, 2)
        a, b = [json.loads((dest / f"{label}.json").read_text()) for label in "ab"]
        self.assertNotEqual(a["history"][0], b["history"][0])
        self.assertEqual(a["history"][1:], b["history"][1:])
        with self.assertRaises(ValueError):
            bench.challenge(self.slug, self.root / "invalid", 3)
        for links in [
            [link, link],
            [dict(link, seq=38)],
            [None],
            [dict(link, seq=True)],
            [dict(link, control_text=gold["span"])],
            [dict(link, control_text=link["span"])],
            [link] * 5,
        ]:
            bench.write(path, dict(gold, links=links))
            with self.assertRaises(ValueError):
                bench.load(self.slug)

    def test_loopx_malformed_batch(self):
        import explore

        for output in ["[]", "[[false]]", "[[0]]", "[[1,1]]", "[[2]]"]:
            with patch.object(
                explore.subprocess,
                "run",
                return_value=explore.subprocess.CompletedProcess([], 0, output),
            ):
                with self.assertRaises(ValueError):
                    explore.loopx_search(self.root, [{"seq": 1}], ["lamp"])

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


class LongWindowGateTests(unittest.TestCase):
    def _build_fixture(self, *, total_events, tool_count, sessions, mark_seqs, task_extra=None):
        history = []
        for i in range(1, total_events + 1):
            sess = f"s{((i - 1) % sessions) + 1}"
            kind = "tool_result" if i <= tool_count else "note"
            history.append(dict(seq=i, session=sess, kind=kind, text=f"reading {i}"))
        marks = [dict(seq=s, span=f"reading {s}", control_text="reading unknown") for s in mark_seqs]
        gold = dict(marks[0], links=marks[1:])
        task = dict(query="reading")
        if task_extra:
            task.update(task_extra)
        return ("ask", task, history, gold)

    def test_check_reports_earliest_gap_and_evidence_sessions(self):
        sample = self._build_fixture(total_events=120, tool_count=100, sessions=12, mark_seqs=[30, 43, 44])
        with patch.object(bench, "load", return_value=sample), patch("builtins.print") as log:
            bench.check("core-sample")
        res = json.loads(log.call_args.args[0])
        self.assertEqual(res["earliest_gap"], 90)
        self.assertEqual(res["evidence_sessions"], 3)
        self.assertTrue(res["chain_windows"]["100"])

    def test_long_panel_rejects_chain_inside_last_100_events(self):
        long_trail = dict(
            panel="long",
            preserved="earlier contract",
            changes="synthetic names",
            competing_seq=2,
            reversal="scope reversed",
        )
        trapped = self._build_fixture(
            total_events=160,
            tool_count=140,
            sessions=4,
            mark_seqs=[65, 66],
            task_extra={"trajectory": long_trail},
        )
        with patch.object(bench, "load", return_value=trapped), self.assertRaisesRegex(ValueError, "last 100"):
            bench.check("long-trapped")

        outside = self._build_fixture(
            total_events=160,
            tool_count=140,
            sessions=4,
            mark_seqs=[50, 51],
            task_extra={"trajectory": long_trail},
        )
        with patch.object(bench, "load", return_value=outside), patch("builtins.print") as log:
            bench.check("long-ok")
        res = json.loads(log.call_args.args[0])
        self.assertFalse(res["chain_windows"]["100"])
        self.assertEqual(res["earliest_gap"], 110)
        self.assertEqual(res["evidence_sessions"], 2)


if __name__ == "__main__":
    unittest.main()
