import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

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
else process.exit(1);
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
            paged = probe.probe(path, [["page", "0"], ["page", "600"]])
            self.assertTrue(
                all(
                    x["target_visible"] and x["failed_calls"] == 0
                    for x in paged["views"]
                )
            )
