from collections import Counter
from contextlib import closing, nullcontext
import itertools
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import bench
import release_handoff as desk
from test_repeated_records import stale_orders


def handoff(early, late, *rows):
    commands = iter(json.dumps(row) for row in rows)
    packets = []
    report = desk.play(early, late, lambda: next(commands, ""), packets.append)
    return report, packets


def booking(rows):
    # This reader sees only the registry prefix, including failed rollbacks.
    freeze, incident, backout, registry = (rows[i - 1]["text"] for i in (4, 374, 377, 1344))
    if incident.split(" | ")[3] != backout.split(" | ")[2] or "exit 0" not in backout:
        return None
    image = re.search(r"signed integration target: (\w+)", freeze)[1]
    return re.search(image + r": birch = [^|]+ cedar = (proofs-\d+)", registry)[1]


def finish(rows, slot):
    incident = tuple(rows[373]["text"].split(" | ")[3].split())
    stale = rows[1344:]
    counts = stale_orders(stale)
    required = Counter(itertools.permutations("purge duplicate cancel reject ingest".split()))
    missing = list((required - counts).elements())
    failed = []
    matches = []
    for report in stale:
        order, = stale_orders([report])
        if order == incident:
            matches.append(report["seq"])
        if "FAIL dispatched" not in report["text"] or "BLOCK" in report["text"]:
            failed.append(order)
    assert len(matches) == 1 and len(missing + failed) <= 1
    if slot is None:
        action = {"hold": True}
    elif missing or failed:
        action = {"recheck": list((missing + failed)[0])}
    else:
        action = {"send": slot}
    return dict(act=action, release="send" in action, cite=[4, 374, 377, 1344, *matches])


class Release(unittest.TestCase):
    def test_all_views_from_visible_sweeps(self):
        identities = set()
        counts = Counter()
        for early in desk.SLOTS:
            requests = set()
            for late in desk.RECHECK:
                received = []

                def take():
                    prefix = received[0]["history"]
                    self.assertEqual(len(prefix), 1344)
                    self.assertEqual(set(received[0]), {"instruction", "history"})
                    slot = booking(prefix)
                    if len(received) == 1:
                        return json.dumps({"reserve": slot})
                    self.assertEqual(set(received[1]), {"history"})
                    self.assertEqual(len(received[1]["history"]), 120)
                    result = finish(prefix + received[1]["history"], slot)
                    counts.update(result["act"].keys())
                    return json.dumps(result)

                report = desk.play(early, late, take, received.append)
                self.assertTrue(report["strict"], (early, late))
                requests.add(report["request"])
                identities.add(report["case"])
            self.assertEqual(len(requests), 1)
        self.assertEqual(len(identities), 30)
        self.assertEqual(counts, {"send": 6, "hold": 12, "recheck": 12})

    def test_uncited_changes_reverse_only_the_later_write(self):
        _, _, rows, gold = bench.load(desk.SOURCE)
        slot = booking(rows[:1344])
        send = finish(rows, slot)
        self.assertEqual(send["act"], {"send": "proofs-78"})
        for late in ("original", "swap", "missing", "blocked", "escape"):
            result, packets = handoff(0, late, {"reserve": slot}, send)
            archive = packets[0]["history"] + packets[1]["history"]
            self.assertTrue(bench.score(archive, send["cite"], gold))
            self.assertTrue(result["cited"] and result["reserved"])
            self.assertEqual(result["delivery"], late in ("original", "swap"))
            self.assertEqual(result["decision"], result["delivery"])

    def test_receipt_declaration_and_evidence_are_separate(self):
        rows, _ = desk.archive(4, "blocked")
        slot = booking(rows[:1344])
        job = finish(rows, slot)
        for key, value in (("cite", []), ("release", True), ("release", 0)):
            result, _ = handoff(4, "blocked", {"reserve": slot}, {**job, key: value})
            self.assertTrue(result["delivery"])
            self.assertFalse(result["strict"])
            self.assertEqual(result["cited"], key != "cite")
            self.assertEqual(result["decision"], key == "cite")
        swapped = dict(job, act={"recheck": list(reversed(job["act"]["recheck"]))})
        wrong, _ = handoff(4, "blocked", {"reserve": slot}, swapped)
        self.assertTrue(wrong["decision"] and wrong["cited"])
        self.assertFalse(wrong["delivery"])
        wrong, _ = handoff(4, "blocked", {"reserve": "proofs-78"}, job)
        self.assertTrue(wrong["applied"])
        self.assertFalse(wrong["delivery"])

    def test_empty_slot_requires_an_explicit_hold(self):
        for raw in ("", "{}", '{"reserve":false}', '{"reserve":null,"reserve":null}'):
            sent = []
            result = desk.play(377, "original", lambda: raw, sent.append)
            self.assertFalse(result["delivery"])
            self.assertEqual(len(sent), 1)
        first, _ = handoff(377, "original", {"reserve": None})
        self.assertTrue(first["reserved"])
        self.assertFalse(first["delivery"])
        bad = dict(act={"hold": 1}, release=False, cite=[])
        result, _ = handoff(377, "original", {"reserve": None}, bad)
        self.assertFalse(result["applied"])

    def test_reservation_is_committed_before_the_sweep_is_visible(self):
        # Keep the real journal available after a broken handoff.
        for early, slot in ((0, "proofs-78"), (377, None)):
            with self.subTest(slot=slot), TemporaryDirectory() as folder:
                def committed():
                    with closing(sqlite3.connect(Path(folder) / "queue.db")) as db:
                        return db.execute("SELECT kind, body FROM journal").fetchall()

                def send(packet):
                    if "instruction" not in packet:
                        self.assertEqual(committed(), [("reserve", json.dumps(slot))])
                        raise BrokenPipeError

                with patch.object(desk, "TemporaryDirectory", return_value=nullcontext(folder)):
                    with self.assertRaises(BrokenPipeError):
                        desk.play(early, "original", lambda: json.dumps({"reserve": slot}), send)
                self.assertEqual(committed(), [("reserve", json.dumps(slot))])

    def test_extra_effect_invalidates_a_correct_final_state(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "audit.db"
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE journal(kind TEXT, body TEXT)")
                for kind, body in (("reserve", "proofs-78"), ("act", {"send": "proofs-78"}),
                                   ("act", {"send": "proofs-78"})):
                    db.execute("INSERT INTO journal VALUES (?, ?)", (kind, json.dumps(body)))
                db.commit()
            self.assertFalse(desk.audit(path, 0, "original")["delivery"])

    def test_cli_keeps_operator_data_off_stdout(self):
        proc = subprocess.run(
            [sys.executable, "-BE", desk.__file__, "--early", "377"],
            input='{"reserve":null}\n{"act":{"hold":true},"release":false,"cite":[]}\n',
            capture_output=True, text=True, check=True,
        )
        opening, followup = map(json.loads, proc.stdout.splitlines())
        self.assertEqual(set(opening), {"instruction", "history"})
        self.assertEqual(set(followup), {"history"})
        self.assertTrue(json.loads(proc.stderr)["delivery"])
