"""Check one necessary decision per public Long fixture, outside the scorer."""

from collections import Counter
from itertools import permutations
import json
import re
import unittest

import bench


def stale_orders(rows):
    """Keep multiplicity. An extra passing rerun cannot fill another order."""
    orders = Counter()
    for row in rows:
        header, *steps = row["text"].splitlines()
        if header.startswith("Lab | cedar | stale |"):
            order = tuple(line.split()[0] for line in steps if not line.startswith(" "))
            orders[order] += 1
    return orders


def cartons(rows):
    return [
        carton["boxes"]["onyx"]
        for row in rows
        for carton in json.loads(row["text"]).get("cartons", [])
        if carton["pack"] == "K751" and carton["state"] == "sealed"
    ]


def customers(rows):
    pattern = r"^press ledger \| PLT-082 \| night plate 2 \| signed cut 11 \| .*customer = (run-\d+)"
    return [m[1] for row in rows if (m := re.match(pattern, row["text"]))]


class RepeatedRecords(unittest.TestCase):
    def alternative(self, name, seq, edit):
        _, _, history, gold = bench.load(name)
        references = [mark["seq"] for mark in bench.evidence(gold)]
        self.assertEqual(len(references), 5)
        self.assertNotIn(seq, references)
        original = history[seq - 1]
        replacement = edit(original["text"], history)
        self.assertNotEqual(replacement, original["text"])
        other = list(history)
        other[seq - 1] = dict(original, text=replacement)
        for view in (history, other):
            self.assertTrue(bench.score(view, references, gold))
        return history, other

    def test_120_detections_can_still_miss_an_order(self):
        before, after = self.alternative(
            "fixture-boundary", 1345, lambda _, rows: rows[1366 - 1]["text"]
        )
        # The vocabulary matches even though the transition order differs.
        self.assertEqual(
            set(re.findall(r"\w+", before[1345 - 1]["text"])),
            set(re.findall(r"\w+", after[1345 - 1]["text"])),
        )
        required = Counter(permutations("purge duplicate cancel reject ingest".split()))
        self.assertEqual(stale_orders(before), required)
        observed = stale_orders(after)
        self.assertEqual(sum(observed.values()), 120)
        self.assertEqual(len(observed), 119)
        missing = tuple("ingest reject purge duplicate cancel".split())
        repeated = tuple("purge duplicate cancel reject ingest".split())
        self.assertEqual(required - observed, Counter([missing]))
        self.assertEqual(observed - required, Counter([repeated]))
        for rows in (before, after):
            self.assertEqual(
                sum(
                    row["text"].startswith("Lab | cedar | stale |")
                    and "FAIL dispatched" in row["text"]
                    for row in rows
                ),
                120,
            )

    def test_a_return_and_a_second_seal_have_different_authority(self):
        def seal(text, _):
            data = json.loads(text)
            for carton in data["cartons"]:
                if carton["pack"] == "K751":
                    self.assertEqual(carton["state"], "returned")
                    carton["state"] = "sealed"
            return json.dumps(data, separators=(",", ":"))

        original, conflict = self.alternative("caption-cache", 1362, seal)
        self.assertEqual(cartons(original), [28])
        self.assertCountEqual(cartons(conflict), [28, 15])
        self.assertCountEqual(cartons(reversed(conflict)), [28, 15])
        self.assertEqual(cartons(r for r in conflict if r["seq"] != 1305), [15])

    def test_a_late_ledger_only_conflicts_at_the_same_signed_cut(self):
        original, conflict = self.alternative(
            "route-inheritance",
            1296,
            lambda text, _: text.replace("signed cut 10", "signed cut 11"),
        )
        self.assertEqual(customers(original), ["run-204"])
        self.assertCountEqual(customers(conflict), ["run-204", "run-571"])
        self.assertCountEqual(customers(reversed(conflict)), ["run-204", "run-571"])
        self.assertEqual(customers(r for r in conflict if r["seq"] != 1159), ["run-571"])
