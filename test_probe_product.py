import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import probe_product as probe


class Probe(unittest.TestCase):
    def test_reject_ambiguous_calls_before_running_a_module(self):
        for args in ([], ["show"], [[]], [[1]], [["--help", "show"]], [["a\0b"]]):
            with (
                self.subTest(args=args),
                self.assertRaisesRegex(ValueError, "argument"),
            ):
                probe.probe(Path("missing.mjs"), args)

    def test_only_length_then_decision_changes(self):
        short, long, changed = probe.fixtures()
        self.assertEqual(
            [len(x[1]["text"]) for x in (short, long, changed)], [120, 1200, 1200]
        )
        self.assertEqual([x[0] for x in (short, long, changed)], [short[0]] * 3)
        self.assertEqual(len(long[1]["text"]), len(changed[1]["text"]))
        self.assertEqual(long[1]["text"][:-24], changed[1]["text"][:-24])
        self.assertEqual(short[1]["text"][-24:], long[1]["text"][-24:])
        self.assertNotEqual(long[1]["text"][-24:], changed[1]["text"][-24:])

    def test_help_and_decoy_cannot_supply_the_decision(self):
        short, long, changed = probe.fixtures()
        answer = long[1]["text"][-24:]
        decoy = long[0]["text"][-24:]
        body = "Example Query " + answer
        row = probe.observe(
            long,
            [body, body],
            [decoy, "wrong" + answer + "word"],
            ["example query", "unrelated"],
        )
        self.assertTrue(row["help_contains_marker"])
        self.assertEqual(row["help_query_matches"], 1)
        self.assertTrue(row["decoy_visible"])
        self.assertFalse(row["target_visible"])
        self.assertNotIn(answer, json.dumps(row))
        self.assertFalse(
            probe.observe(changed, ["help", "help"], [answer], [])["target_visible"]
        )
        self.assertTrue(
            probe.observe(short, ["", ""], ["prefix", answer], [])["target_visible"]
        )

    def test_identical_help_is_an_observation_even_for_a_rank_list(self):
        history = next(probe.fixtures())
        ids = "[2,1]"
        row = probe.observe(history, [ids, ids], [ids, ids, "", ids + "\n"], [])
        self.assertEqual(row["calls_matching_help"], 2)
        self.assertIsNone(row["first_target_call"])
        for help_texts in ([ids, "different"], ["", ""], [" ", " "]):
            self.assertIsNone(
                probe.observe(history, help_texts, [ids], [])["calls_matching_help"]
            )

    def test_first_complete_reply_excludes_help_and_does_not_join_fragments(self):
        history = next(probe.fixtures())
        marker = history[1]["text"][-24:]
        outputs = ["", marker[:12], marker[12:], marker, marker]
        row = probe.observe(history, [marker, marker], outputs, [])
        self.assertEqual(row["first_target_call"], 4)
        self.assertEqual(row["calls_matching_help"], 2)
        self.assertTrue(row["target_visible"])
        self.assertNotIn(marker, json.dumps(row))

    def test_wait_for_complete_probe_receipts(self):
        def receipt(call):
            return json.dumps(
                dict(call=call, attempts=max(0, call - 2), ok=True, size=4, ms=call)
            ).encode() + b"\n"

        help_rows = receipt(1) + receipt(2)
        complete = help_rows + receipt(3)
        sealed = complete + b'{"sealed":3}\n'

        def run(snapshots):
            def docker(command, *args, **kwargs):
                if command == "logs":
                    return next(snapshots)
                if command == "exec":
                    return b"data"

            with (
                TemporaryDirectory() as tmp,
                patch.object(probe.native, "attach_candidate", return_value="digest"),
                patch.object(probe.native, "docker", side_effect=docker),
                patch("time.sleep"),
            ):
                task = Path(tmp)
                (task / "environment").mkdir()
                return probe.exercise(task, None, next(probe.fixtures()), [["show"]], [])

        row = run(iter([receipt(1), help_rows, help_rows, complete, sealed]))
        self.assertEqual((row["calls"], row["output_bytes"], row["worker_ms"]), (3, 12, 6))
        self.assertEqual(row["calls_matching_help"], 1)
        self.assertIsNone(row["worker_bytes_through_target"])
        with self.assertRaisesRegex(RuntimeError, "missing recall end record"):
            run(iter([help_rows] + [complete] * 20))
        with self.assertRaisesRegex(ValueError, "incomplete worker receipts"):
            run(iter([help_rows, help_rows + b'{"sealed":2}\n']))
        with self.assertRaisesRegex(ValueError, "incomplete worker receipts"):
            run(iter([help_rows, complete + receipt(4) + b'{"sealed":4}\n']))

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_PROBE_DOCKER"), "requires pinned local images"
    )
    def test_recall_transport(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "module.mjs"
            path.write_text("""import {readFileSync} from 'node:fs';
const {history,argv}=JSON.parse(readFileSync(0,'utf8'));
if (argv[0]==='--help') console.log('usage: page');
else if (argv[0]==='page') console.log(history[1].text.slice(Number(argv[1]),Number(argv[1])+600));
else { process.stdout.write("partial"); process.exitCode=1; }
""")
            result = probe.probe(path, [["page", "0"], ["bad"]])
            a, b, c = result["views"]
            self.assertEqual(
                [a["target_visible"], b["target_visible"], c["target_visible"]],
                [True, False, False],
            )
            self.assertTrue(
                all(x["failed_calls"] == 1 and x["calls"] == 4 for x in result["views"])
            )
            self.assertEqual([x["first_target_call"] for x in (a, b, c)], [1, None, None])
            self.assertEqual(a["worker_bytes_through_target"], a["output_bytes"] - 7)
            self.assertIsNone(b["worker_bytes_through_target"])
            paged = probe.probe(path, [["page", "0"], ["page", "600"]])
            self.assertTrue(
                all(
                    x["target_visible"] and x["failed_calls"] == 0
                    for x in paged["views"]
                )
            )

            retry = probe.probe(path, [["bad"], ["page", "0"], ["page", "600"]])
            short, long, changed = retry["views"]
            self.assertEqual(
                [x["first_target_call"] for x in retry["views"]], [2, 3, 3]
            )
            self.assertEqual(
                short["worker_bytes_through_target"], a["worker_bytes_through_target"] + 7
            )
            self.assertLess(short["worker_bytes_through_target"], short["output_bytes"])
            for view in (long, changed):
                self.assertEqual(view["worker_bytes_through_target"], view["output_bytes"])
