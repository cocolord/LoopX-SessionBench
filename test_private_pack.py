import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import audit_decisions
import autonomous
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

    def test_old_public_text_follows_an_event_across_renumbering(self):
        west = self.pack / "tasks/west"
        write_history(west, ["intake", "bridge paint", "bridge inspected span west"])
        key = west / "judgment.json"
        bench.write(key, dict(json.loads(key.read_text()), seq=3))
        ref = "a" * 40 + ":prior"
        archived = (
            "unrelated",
            {},
            [{"text": "bridge  inspected span west"}, {"text": "bridge paint"}],
            {"seq": 1, "span": "inspected span west", "control_text": "bridge hold"},
        )
        baseline = audit_decisions.audit_pack(self.pack)
        with patch("case_review.read_case", return_value=archived) as load:
            report = audit_decisions.audit_pack(self.pack, published=[ref, ref])
            load.assert_called_once_with("a" * 40, "prior")
        self.assertEqual(report.pop("published_cases")["count"], 1)
        for stage, n in [("checkpoint", 0), ("final", 1)]:
            self.assertEqual(
                report["stages"][stage].pop("published_background"),
                dict(
                    attempted=0,
                    exact=0,
                    complete=0,
                    families_with_complete=0,
                    overflow=0,
                ),
            )
            self.assertEqual(
                report["stages"][stage].pop("published_background_tie")["attempted"], 0
            )
            control = report["stages"][stage].pop("published_control")
            self.assertEqual(control["attempted"], 0)
            for probe in (
                "published_text",
                "published_text_or_control",
                "published_span",
                "published_span_collapsed",
            ):
                self.assertEqual(
                    report["stages"][stage].pop(probe),
                    dict(
                        attempted=n,
                        exact=n,
                        complete=n,
                        families_with_complete=n,
                        overflow=0,
                    ),
                )
        self.assertEqual(report, baseline)
        self.assertNotIn("inspected span", json.dumps(report))

    def test_archived_controls_have_separate_and_combined_budgets(self):
        # A prior replacement becomes necessary in a different history.
        original = "bridge engineer accepted west"
        control = "bridge inspected span east"
        prior = (
            "", {}, [{"text": original}, {"text": "bridge old inspection"}],
            {
                "seq": 1, "span": "accepted west", "control_text": "bridge closed for orders",
                "links": [{
                    "seq": 2, "span": "old inspection",
                    "control_text": control.replace(" ", "  "),
                }],
            },
        )
        write_history(self.pack / "tasks/east", [control] + [original] * 5)
        west = self.pack / "tasks/west"
        write_history(west, [original, "new bridge report", "bridge closed for orders"])
        key = west / "judgment.json"
        link = dict(
            seq=3,
            span="closed for orders",
            control_text="bridge not inspected",
            control_accept="ask again",
        )
        bench.write(key, dict(json.loads(key.read_text()), span="accepted west", links=[link]))
        with patch("case_review.read_case", return_value=prior):
            report = audit_decisions.audit_pack(
                self.pack, published=["a" * 40 + ":prior", "b" * 40 + ":other"]
            )
        early = report["stages"]["checkpoint"]
        self.assertEqual(early["published_control"]["exact"], 1)
        self.assertEqual(early["published_text_or_control"]["overflow"], 1)
        self.assertEqual(early["published_text_or_control"]["complete"], 0)
        final = report["stages"]["final"]
        for probe in ("published_text", "published_control"):
            self.assertEqual(final[probe]["attempted"], 1)
            self.assertEqual(final[probe]["complete"], 0)
        self.assertEqual(final["published_text_or_control"]["exact"], 1)
        self.assertEqual(final["published_text_or_control"]["families_with_complete"], 1)
        self.assertNotIn("bridge", json.dumps(report))

    def test_old_public_text_does_not_use_gold_to_break_ties(self):
        # The last match is required. The other five only appeared in prior labels.
        lines = [f"bridge batch {i}" for i in range(5)] + ["bridge inspected span west"]
        write_history(
            self.pack / "tasks/east", ["bridge inspected span east"] + lines[:4]
        )
        west = self.pack / "tasks/west"
        write_history(west, lines)
        key = west / "judgment.json"
        bench.write(key, dict(json.loads(key.read_text()), seq=6))
        refs = ["a" * 40 + ":first", "b" * 40 + ":second"]
        prior = [
            (
                "",
                {},
                [{"text": s} for s in group],
                {
                    "seq": 1,
                    "span": group[0],
                    "control_text": "bridge hold",
                    "links": [
                        {"seq": i, "span": group[i - 1], "control_text": "bridge hold"}
                        for i in (2, 3)
                    ],
                },
            )
            for group in (lines[:3], lines[3:])
        ]
        with patch("case_review.read_case", side_effect=prior):
            report = audit_decisions.audit_pack(self.pack, published=refs)
        final = report["stages"]["final"]["published_text"]
        self.assertEqual(final["overflow"], 1)
        self.assertEqual(final["complete"], 0)
        self.assertEqual(
            report["stages"]["checkpoint"]["published_text"]["complete"], 0
        )
        self.assertEqual(report["stages"]["final"]["published_span"], final)

    def test_published_span_survives_wrapping_and_counts_event_positions(self):
        west = self.pack / "tasks/west"
        write_history(west, [
            "archived bridge record and more text",
            "[archive] bridge inspected span west",
            "bridge batch queued",
        ])
        key = west / "judgment.json"
        bench.write(key, dict(json.loads(key.read_text()), seq=2))
        prior = (
            "prior handoff",
            {},
            [{"text": "bridge inspected span west"}, {"text": "bridge record"}],
            {
                "seq": 1, "span": "inspected span west",
                "control_text": "bridge hold",
                "links": [{"seq": 2, "span": "bridge record", "control_text": "bridge hold"}],
            },
        )
        # A second public key overlaps the first one in a single event.
        other = ("other", {}, [{"text": "bridge inspected span west"}],
                 {"seq": 1, "span": "bridge inspected span", "control_text": "hold"})
        with patch("case_review.read_case", side_effect=[prior, other]):
            report = audit_decisions.audit_pack(
                self.pack, published=["a" * 40 + ":prior", "b" * 40 + ":other"]
            )
        final = report["stages"]["final"]
        self.assertEqual(final["published_text"]["attempted"], 0)
        self.assertEqual(
            final["published_span"],
            dict(attempted=1, exact=0, complete=1, families_with_complete=1, overflow=0),
        )
        self.assertNotIn("inspected span", json.dumps(report))

    def test_reflowed_quotes_have_their_own_positions_and_budget(self):
        quote = "release  pending"
        prior = ("", {}, [{"text": quote}], {"seq": 1, "span": quote, "control_text": "hold"})
        write_history(
            self.pack / "tasks/east",
            ["bridge inspected span east release\npending",
             "bridge Release pending", "release", "pending"],
        )
        # One literal match, six after whitespace folding. Never trim with the key.
        write_history(
            self.pack / "tasks/west",
            ["bridge inspected span west " + quote, "bridge closed"]
            + [f"build {i} release\tpending" for i in range(5)],
        )
        with patch("case_review.read_case", return_value=prior):
            report = audit_decisions.audit_pack(self.pack, published=["a" * 40 + ":old"])
        early = report["stages"]["checkpoint"]
        self.assertEqual(early["published_text"]["attempted"], 0)
        self.assertEqual(early["published_span"]["attempted"], 0)
        self.assertEqual(early["published_span_collapsed"]["exact"], 1)
        final = report["stages"]["final"]
        self.assertEqual(final["published_span"]["exact"], 1)
        self.assertEqual(final["published_span_collapsed"]["overflow"], 1)
        self.assertEqual(final["published_span_collapsed"]["complete"], 0)
        self.assertNotIn("pending", json.dumps(report))

    def test_background_predicts_a_shift_even_when_the_quote_is_gone(self):
        archived = (
            "",
            {},
            [{"text": s} for s in ("opened bay", "bridge old check", "bridge paint")],
            {"seq": 2, "span": "old check", "control_text": "hold"},
        )
        for name, items, mark in (
            (
                "east",
                [
                    "opened bay",
                    "no change",
                    "bridge paint",
                    "bridge inspected span east",
                ],
                4,
            ),
            (
                "west",
                ["start", "opened  bay", "bridge inspected span west", "bridge paint"],
                3,
            ),
        ):
            folder = self.pack / "tasks" / name
            write_history(folder, items)
            key = folder / "judgment.json"
            bench.write(key, dict(json.loads(key.read_text()), seq=mark))
        with patch("case_review.read_case", return_value=archived):
            report = audit_decisions.audit_pack(
                self.pack, published=["a" * 40 + ":old"]
            )
        early = report["stages"]["checkpoint"]
        final = report["stages"]["final"]
        self.assertEqual(early["published_background"]["attempted"], 1)
        self.assertEqual(early["published_background"]["complete"], 0)
        self.assertEqual(final["published_span_collapsed"]["attempted"], 0)
        self.assertEqual(
            final["published_background"],
            dict(
                attempted=1, exact=1, complete=1, families_with_complete=1, overflow=0
            ),
        )
        self.assertNotIn("opened", json.dumps(report))

    def test_tied_public_versions_do_not_hide_a_shared_prediction(self):
        prior = (
            "", {},
            [{"text": s} for s in ("bridge opened", "old check", "closed")],
            {"seq": 2, "span": "old check", "control_text": "hold"},
        )
        for name, texts, seq in (
            ("east", ["bridge opened", "new", "closed", "bridge inspected span east"], 4),
            ("west", ["intro", "bridge opened", "bridge inspected span west", "closed"], 3),
        ):
            folder = self.pack / "tasks" / name
            write_history(folder, texts)
            key = folder / "judgment.json"
            bench.write(key, dict(json.loads(key.read_text()), seq=seq))
        with patch("case_review.read_case", return_value=prior):
            report = audit_decisions.audit_pack(
                self.pack, published=[c * 40 + ":prior" for c in "ab"]
            )
        for stage, exact in (("checkpoint", 0), ("final", 1)):
            row = report["stages"][stage]
            self.assertEqual(row["published_background"]["attempted"], 0)
            self.assertEqual(
                row["published_background_tie"],
                dict(attempted=1, exact=exact, complete=exact,
                     families_with_complete=exact, overflow=0),
            )
        self.assertNotIn("opened", json.dumps(report))

    def test_all_strongest_offsets_must_agree_without_trimming(self):
        probe = audit_decisions.background_predictions
        keys = ("a", "b", "c", "d", "e")
        left = ({1, 3}, {"b": 2, "d": 4})
        right = ({2, 4}, {"b": 3, "d": 5})
        weak = ({3}, {"d": 4})
        self.assertEqual(probe(keys, [left, weak]), ({1, 3}, None))
        self.assertEqual(probe(keys, [left, right, weak]), (None, {1, 3}))
        self.assertIsNone(audit_decisions.shifted_ids(keys, [left, right]))
        self.assertEqual(probe(keys, [weak, weak]), (None, None))
        for marks in ({1}, {1, 5}, {1, 3, 6}):
            conflict = (marks, left[1])
            for refs in ([left, right, conflict], [conflict, right, left]):
                self.assertEqual(probe(keys, refs), (None, None))

    def test_background_abstains_on_ambiguous_or_partial_alignment(self):
        prior = ("a", "b", "c", "d", "e")
        marked = {1, 5}
        ref = (marked, {"b": 2, "c": 3, "d": 4})
        predict = audit_decisions.shifted_ids
        self.assertEqual(predict(prior, [ref]), marked)
        self.assertIsNone(predict(prior, [ref, ({2}, ref[1])]))
        self.assertIsNone(predict(prior[1:], [ref]))
        self.assertIsNone(predict(prior[:-1], [ref]))
        self.assertIsNone(predict(("b", "c", "d", "c", "b"), [ref]))
        self.assertEqual(audit_decisions.unique_positions("abaca"), {"b": 2, "c": 4})

    def test_published_marks_cannot_supply_background_votes(self):
        old = [{"text": s} for s in ("first", "another", "last")]
        gold = {
            "seq": 1, "span": "first", "control_text": "hold",
            "links": [{"seq": 3, "span": "last", "control_text": "hold"}],
        }
        with patch("case_review.read_case", return_value=("", {}, old, gold)):
            _, _, _, backgrounds = audit_decisions.published_evidence(["a" * 40 + ":old"])
        keys = private_pack.event_keys(old)
        self.assertIsNone(audit_decisions.shifted_ids(keys, backgrounds))

    def test_missing_published_case_does_not_disclose_inputs(self):
        for args in ([], ["--pack", str(self.pack)]):
            proc = subprocess.run(
                [
                    sys.executable,
                    audit_decisions.__file__,
                    *args,
                    "--published-case",
                    "bad:unreleased-name",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 2)
            self.assertEqual(proc.stdout, "")
            self.assertNotIn("unreleased-name", proc.stderr)
            self.assertNotIn(str(self.pack), proc.stderr)

    def test_audit_rejects_transient_handoff_change(self):
        brief = self.pack / "tasks/east/instruction.md"
        original = brief.read_bytes()
        load = bench.load
        swapped = False

        def swap_during_read(name, **kwargs):
            nonlocal swapped
            if swapped or not labels.called or name != "east":
                return load(name, **kwargs)
            swapped = True
            try:
                brief.write_text("Which bridge needs paint?")
                return load(name, **kwargs)
            finally:
                brief.write_bytes(original)

        # Public labels are collected after admission. Restore the original
        # before the final digest check so only a read-time check can catch it.
        with (
            patch.object(audit_decisions, "public_labels", return_value=[]) as labels,
            patch.object(bench, "load", side_effect=swap_during_read),
            self.assertRaisesRegex(ValueError, "external task changed"),
        ):
            audit_decisions.audit_pack(self.pack)
        self.assertEqual(brief.read_bytes(), original)

    def test_handoff_audit_keeps_pools_and_stages_separate(self):
        # Identical handoffs, different required positions.
        west = self.pack / "tasks/west"
        key = west / "judgment.json"
        bench.write(key, dict(json.loads(key.read_text()), seq=2, span="bridge paint"))
        # A second checkpoint task must not count as another family.
        sibling = self.pack / "tasks/north"
        shutil.copytree(self.pack / "tasks/east", sibling)
        write_history(sibling, ["bridge inspected span north", "bridge column"])
        refs = [
            ("training", "bridge inspection", [1, 2]),
            ("other", "Which bridge inspection applies?", [2]),
        ]
        plan = [dict(stage="develop", family="training")]
        with (
            patch.object(audit_decisions, "public_labels", return_value=refs),
            patch.object(builder, "groups", return_value=plan),
        ):
            report = audit_decisions.audit_pack(self.pack)
        self.assertEqual(report["pack_sha256"], private_pack.verify(self.pack)[1])
        for stage, n, public in [("checkpoint", 2, 0), ("final", 1, 1)]:
            self.assertEqual(
                report["stages"][stage],
                dict(
                    tasks=n,
                    families=1,
                    develop=dict(
                        candidates=1,
                        attempted=n,
                        exact=0,
                        complete=n,
                        families_with_complete=1,
                    ),
                    public=dict(
                        candidates=2,
                        attempted=n,
                        exact=public,
                        complete=public,
                        families_with_complete=public,
                    ),
                ),
            )

    def test_handoff_audit_distinguishes_abstention_and_invalid_addresses(self):
        refs = [("training", "bridge", [1, 3]), ("other", "bridge", [1])]
        with (
            patch.object(audit_decisions, "public_labels", return_value=refs),
            patch.object(
                builder,
                "groups",
                return_value=[dict(stage="develop", family="training")],
            ),
        ):
            result = audit_decisions.audit_pack(self.pack)["stages"]["checkpoint"]
        self.assertEqual(result["develop"]["attempted"], 1)
        self.assertEqual(result["develop"]["complete"], 0)
        self.assertEqual(result["public"]["attempted"], 0)
        self.assertEqual(result["public"]["complete"], 0)

    def test_handoff_audit_cli_does_not_disclose_bad_pack(self):
        (self.pack / "unreleased-name").touch()
        for flags in (
            [],
            ["--public-handoffs"],
            ["--panel-stdin"],
            ["--tail-tokens", "2"],
            ["--limit", "5"],
        ):
            result = subprocess.run(
                [sys.executable, audit_decisions.__file__, "--pack", self.pack, *flags],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("unreleased-name", result.stderr)
            self.assertNotIn(str(self.pack), result.stderr)
            if flags:
                self.assertNotIn("invalid or changed evaluation pack", result.stderr)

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

    def test_grading_cannot_mix_two_pack_versions(self):
        # A refresh between executions must not change the second answer key.
        other = self.pack / "tasks/second"
        shutil.copytree(self.pack / "tasks/east", other)
        write_history(other, ["bridge inspected span second", "bridge painted"])
        run = self.pack.parent / "run"
        builder.init(run, self.pack)
        module = run / "workspace/retriever.mjs"
        calls = []

        def refresh(source, data):
            calls.append(data["history"][0]["text"])
            write_history(other, ["bridge paint", "bridge inspected span second"])
            key = other / "judgment.json"
            bench.write(key, dict(json.loads(key.read_text()), seq=2))
            return [1]

        with patch.object(builder, "run_module", side_effect=refresh):
            with self.assertRaisesRegex(ValueError, "changed"):
                builder.submit(run, "checkpoint", module, self.pack)
        self.assertEqual(calls, ["bridge inspected span east"])
        self.assertFalse((run / "checkpoint/results.json").exists())
        with self.assertRaisesRegex(ValueError, "changed benchmark"):
            builder.submit(run, "checkpoint", module, self.pack)

    def test_release_checks_raw_bytes_of_each_file_before_decoding(self):
        folder = self.pack / "tasks/west"
        brief = folder / "instruction.md"
        brief.write_bytes(b"Which bridge inspection applies?\r\nPlease check.")
        release = private_pack.inspect_pack(self.pack)
        expected = bench.load("west", root=folder.parent)
        self.assertEqual(release.load("west"), expected)
        for name in sorted(bench.FILES):
            with self.subTest(file=name):
                path = folder / name
                original = path.read_bytes()
                path.write_bytes(original + b"\n")
                with self.assertRaisesRegex(ValueError, "changed"):
                    release.load("west")
                path.write_bytes(original)
        self.assertEqual(release.load("west"), expected)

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

    def test_resegmented_public_episode(self):
        with TemporaryDirectory() as d, patch.object(bench, "TASKS", Path(d)):
            source = self.pack / "tasks/east"
            public = shutil.copytree(source, Path(d) / "original")
            write_history(
                public,
                ["bridge inspected span east", "bridge paint dried", "reopen bridge at noon"],
                family="public",
            )
            for texts in (
                ["bridge inspected span", "east bridge paint", "dried reopen bridge at noon"],
                ["bridge inspected span east bridge paint dried", "reopen bridge at noon"],
            ):
                with self.subTest(texts=texts):
                    write_history(source, texts)
                    with self.assertRaisesRegex(ValueError, "resegmented"):
                        private_pack.verify(self.pack)
            write_history(
                source,
                ["bridge inspected span", "east bridge paint", "dried reopen bridge at dusk"],
            )
            self.assertEqual(len(private_pack.verify(self.pack)[0]), 2)

    def test_resegmented_external_episode(self):
        tasks = self.pack / "tasks"
        first = ["bridge inspected span。", "bridge 封闭。重测。", "reroute"]
        split = ["bridge inspected span。", "bridge 封闭。", "重测。", "reroute"]
        write_history(tasks / "east", first)
        write_history(tasks / "west", split)
        with self.assertRaisesRegex(ValueError, "resegmented"):
            private_pack.verify(self.pack)
        write_history(tasks / "west", ["bridge inspected span west", "bridge open"])
        variant = shutil.copytree(tasks / "east", tasks / "variant")
        write_history(variant, split)
        self.assertEqual(len(private_pack.verify(self.pack)[0]), 3)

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

    def test_replayed_evidence_across_rewritten_histories(self):
        def episode(folder, family, texts, first, second):
            write_history(folder, texts, family=family)
            judgment = json.loads((folder / "judgment.json").read_text())
            link = dict(
                seq=second,
                span="cleared on Tuesday",
                control_text="Permit pending",
                control_accept="Check the permit",
            )
            bench.write(
                folder / "judgment.json", dict(judgment, seq=first, links=[link])
            )

        tasks = self.pack / "tasks"
        east = tasks / "east"
        west = tasks / "west"
        inspection = "bridge inspected span 9"
        permit = "Permit cleared on Tuesday"
        episode(east, "east", [inspection, "bridge paint", permit], 1, 3)
        replay = [permit, "bridge closed", "new notice", "bridge  inspected span 9"]
        episode(west, "west", replay, 4, 1)
        with TemporaryDirectory() as d, patch.object(bench, "TASKS", Path(d)):
            with self.assertRaisesRegex(ValueError, "reused evidence"):
                private_pack.verify(self.pack)

            # A shared inspection with a different permit is not a complete replay.
            other = ["Rail cleared on Tuesday", "bridge survey", inspection]
            episode(west, "west", other, 3, 1)
            sibling = shutil.copytree(east, tasks / "sibling")
            episode(sibling, "east", replay, 4, 1)
            self.assertEqual(len(private_pack.verify(self.pack)[0]), 3)

            public = Path(d) / "original"
            shutil.move(sibling, public)
            episode(public, "released", replay, 4, 1)
            bench.write(self.pack / "lineage.json", self.lineage())
            with self.assertRaisesRegex(ValueError, "reused evidence"):
                private_pack.verify(self.pack)

    def test_replay_combines_marked_events_from_separate_public_tasks(self):
        tasks = self.pack / "tasks"
        west = tasks / "west"
        inspection = "bridge inspected span west"
        permit = "permit cleared on Tuesday"
        judgment = json.loads((west / "judgment.json").read_text())
        link = dict(
            seq=3,
            span="cleared on Tuesday",
            control_text="bridge permit pending",
            control_accept="check the permit",
        )
        bench.write(west / "judgment.json", dict(judgment, links=[link]))
        with TemporaryDirectory() as d, patch.object(bench, "TASKS", Path(d)):
            first = shutil.copytree(tasks / "east", Path(d) / "first")
            second = shutil.copytree(first, Path(d) / "second")
            write_history(first, [inspection, "bridge plan"], family="north")
            write_history(second, ["bridge " + permit, "bridge cost"], family="south")
            bench.write(
                second / "judgment.json",
                dict(judgment, span="cleared on Tuesday"),
            )
            # The two sources have different names and the map claims disjointness.
            bench.write(self.pack / "lineage.json", self.lineage())
            for stage in ("checkpoint", "final"):
                other = "final" if stage == "checkpoint" else "checkpoint"
                bench.write(
                    self.pack / "groups.json", {stage: ["west"], other: ["east"]}
                )
                for label, replay in (("bridge  ", True), ("rail bridge ", False)):
                    write_history(
                        west, [inspection, "bridge reopening", label + permit]
                    )
                    if replay:
                        with self.assertRaisesRegex(ValueError, "reused evidence"):
                            private_pack.verify(self.pack)
                    else:
                        self.assertEqual(len(private_pack.verify(self.pack)[0]), 2)

    def test_public_control_events_are_searchable_even_without_originals(self):
        west = self.pack / "tasks" / "west"
        permit = "bridge permit cleared on Tuesday"
        inspection = "bridge inspected span west"
        judgment = json.loads((west / "judgment.json").read_text())
        link = dict(
            seq=3,
            span="cleared on Tuesday",
            control_text="bridge permit pending",
            control_accept="check the permit",
        )
        bench.write(west / "judgment.json", dict(judgment, links=[link]))
        with TemporaryDirectory() as d, patch.object(bench, "TASKS", Path(d)):
            public = shutil.copytree(west, Path(d) / "prior")
            write_history(
                public,
                ["bridge permit withdrawn", "bridge inspected span old"],
                family="prior",
            )
            bench.write(
                public / "judgment.json",
                dict(
                    judgment,
                    seq=2,
                    span="inspected span old",
                    control_text=inspection,
                    links=[
                        dict(link, seq=1, span="permit withdrawn", control_text=permit)
                    ],
                ),
            )
            bench.write(self.pack / "lineage.json", self.lineage())
            for first in (inspection, "bridge inspected span old"):
                write_history(
                    west,
                    [first, "bridge reopened", "bridge  permit cleared on Tuesday"],
                )
                with self.assertRaisesRegex(ValueError, "reused evidence"):
                    private_pack.verify(self.pack)
            write_history(west, [inspection, "bridge reopened", "rail " + permit])
            self.assertEqual(len(private_pack.verify(self.pack)[0]), 2)

    def test_common_boilerplate_does_not_establish_reuse(self):
        self.assertFalse(private_pack.single_edit(("a", "a", "b"), ("a", "a", "c")))
        self.assertFalse(private_pack.single_edit(("a", "b"), ("a", "c")))

    def lineage(self):
        return dict(
            public={p.name: ["s-31"] for p in bench.TASKS.iterdir() if p.is_dir()},
            retired=["s-52"],
            external={"east": ["s-71", "s-72"], "west": ["s-83"]},
        )

    def test_source_check_and_release_drift(self):
        manifest = self.pack / "lineage.json"
        self.assertEqual(
            private_pack.verify(self.pack)[0][0]["source_check"], "unrecorded"
        )
        doc = self.lineage()
        bench.write(manifest, doc)
        run = self.pack.parent / "run"
        builder.init(run, self.pack)
        row, data, _ = next(builder.cases("checkpoint", self.pack))
        self.assertEqual(row["source_check"], "declared_disjoint")
        self.assertNotIn("s-71", json.dumps([row, data]))
        for file in (run / "workspace").iterdir():
            self.assertNotIn("s-71", file.read_text())
        doc["external"]["east"] = ["s-71", "s-73"]
        bench.write(manifest, doc)
        for remove in (False, True):
            if remove:
                manifest.unlink()
            with self.assertRaisesRegex(ValueError, "changed benchmark"):
                builder.submit(
                    run, "checkpoint", run / "workspace/retriever.mjs", self.pack
                )

    def test_reviewed_pack_before_workspace_creation(self):
        def groups(*args):
            return json.loads(
                subprocess.check_output(
                    [sys.executable, builder.__file__, "groups", "--pack", self.pack, *args]
                )
            )

        manifest = self.pack / "lineage.json"
        bench.write(manifest, self.lineage())
        review = groups("--with-digest")
        self.assertEqual(review["groups"], groups())
        self.assertNotIn("s-71", json.dumps(review))
        expected = review["pack_sha256"]
        self.assertEqual(expected, private_pack.verify(self.pack)[1])

        run = self.pack.parent / "run"
        work = self.pack.parent / "solver"
        assignment = self.pack / "groups.json"
        original = assignment.read_bytes()
        bench.write(assignment, dict(checkpoint=["west"], final=["east"]))
        with self.assertRaisesRegex(ValueError, "pack digest mismatch"):
            autonomous.prepare(run, work, 30, self.pack, pack_sha256=expected)
        self.assertFalse(run.exists())
        self.assertFalse(work.exists())

        assignment.write_bytes(original)
        manifest.unlink()
        with self.assertRaisesRegex(ValueError, "pack digest mismatch"):
            builder.init(run, self.pack, pack_sha256=expected)
        self.assertFalse(run.exists())
        with self.assertRaisesRegex(ValueError, "external pack required"):
            builder.init(run, pack_sha256=expected)
        self.assertFalse(run.exists())

        bench.write(manifest, self.lineage())
        builder.init(run, self.pack, pack_sha256=expected)
        self.assertEqual((run / "version").read_text(), builder.fingerprint(self.pack))
        for file in (run / "workspace").iterdir():
            self.assertNotIn(expected, file.read_text())

    def test_independent_names_and_text_do_not_erase_exposure(self):
        doc = self.lineage()
        # Same format, unrelated reports. Only the operator can link their sources.
        write_history(
            self.pack / "tasks/west", ["bridge inspected span clear", "bridge reopened"]
        )
        for source in ("s-31", "s-52", "s-72"):
            doc["external"]["west"] = ["s-83", source]
            bench.write(self.pack / "lineage.json", doc)
            with self.assertRaisesRegex(ValueError, "source reused") as caught:
                private_pack.verify(self.pack)
            self.assertNotIn(source, str(caught.exception))
        write_history(
            self.pack / "tasks/east",
            ["bridge inspected span east", "bridge paint", "first check"],
        )
        extra = shutil.copytree(self.pack / "tasks/east", self.pack / "tasks/retry")
        write_history(
            extra, ["bridge inspected span east", "bridge paint", "second check"]
        )
        doc["external"]["west"] = ["s-83"]
        doc["external"]["retry"] = ["s-72"]
        bench.write(self.pack / "lineage.json", doc)
        self.assertEqual(len(private_pack.verify(self.pack)[0]), 3)

    def test_invalid_lineage_never_falls_back(self):
        manifest = self.pack / "lineage.json"
        doc = self.lineage()
        rows = [dict(task=x, family=x) for x in ("east", "west")]
        public = set(doc["public"])
        for bad in (
            dict(doc, public={}),
            dict(doc, external={"east": ["s-71"]}),
            dict(doc, external=dict(doc["external"], stale=["s-71"])),
            dict(doc, retired=None),
            dict(doc, other=[]),
        ):
            with self.assertRaises(ValueError):
                private_pack.check_lineage(json.dumps(bad), public, rows)
        for ids in ([], "s-71", [True], ["s-01"], ["s-71", "s-71"], ["unknown"]):
            doc["external"]["east"] = ids
            with self.assertRaisesRegex(ValueError, "source aliases"):
                private_pack.check_lineage(json.dumps(doc), public, rows)
        manifest.write_text('{"public": {}, "public": {}}')
        with self.assertRaisesRegex(ValueError, "duplicate JSON field"):
            private_pack.verify(self.pack)
        manifest.unlink()
        manifest.symlink_to(self.pack / "missing")
        with self.assertRaisesRegex(ValueError, "regular data"):
            private_pack.verify(self.pack)

    def test_links(self):
        p = self.pack / "tasks/west/history.jsonl"
        p.unlink()
        p.symlink_to(self.pack / "tasks/east/history.jsonl")
        with self.assertRaises(ValueError):
            private_pack.verify(self.pack)
