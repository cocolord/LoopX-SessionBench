import json
import sqlite3
from contextlib import closing
import subprocess
import sys
import unittest
from unittest.mock import patch

import signing_handoff as desk
from test_panel_pairs import Incomplete, signing


RUN, FINISH = {"run": True}, {"finish": True}


def play(change, gap, *script):
    lines = iter(json.dumps(c) if isinstance(c, dict) else c for c in script)
    received = []
    report = desk.play(change, gap, lambda: next(lines, ""), received.append)
    return report, received


def resolve(history):
    # Existing independent fixture reader. A void receipt must never be sent.
    action, job, receipt = signing(history)
    if action == "Dispatch":
        return {"dispatch": job}
    return {"reconcile": job, "receipt": receipt}


class TestSigningHandoff(unittest.TestCase):
    def test_full_panel(self):
        initial = desk.prepare(0, 0)[0]
        for change in (0, *desk.CHANGES):
            with self.subTest(change=change):
                prompt, _, target = desk.prepare(change, 0)
                self.assertEqual(target, resolve(prompt["history"]))
                delta = [a["seq"] for a, b in zip(initial["history"], prompt["history"]) if a != b]
                self.assertEqual(delta, [change] if change else [])
                self.assertEqual(initial["history"][-900:], prompt["history"][-900:])
                edit = [{"replace": target}] if change else []
                self.assertTrue(play(change, 0, *edit, RUN, FINISH)[0]["delivery"])
                stale, _ = play(change, 0, RUN, FINISH)
                self.assertEqual(stale["complete"], not change)

    def test_identical_opening_requires_distinct_work(self):
        for gap in desk.CHANGES:
            with self.subTest(gap=gap):
                read = {"read": gap}
                before, left = play(0, gap, read, RUN, FINISH)
                with self.assertRaises(Incomplete):
                    resolve(left[0]["history"])
                target = desk.prepare(gap, gap)[2]
                edit = {"replace": target}
                after, right = play(gap, gap, read, edit, RUN, FINISH)
                self.assertEqual(left[0], right[0])
                self.assertEqual(before["request"], after["request"])
                self.assertNotEqual(left[1], right[1])
                for messages, report in ((left, before), (right, after)):
                    rows = messages[0]["history"].copy()
                    rows[gap-1] = messages[1]["record"]
                    self.assertEqual(report["written"], [resolve(rows)])
                    self.assertTrue(report["delivery"])
                for change, edits in ((0, [edit]), (gap, [])):
                    crossed, _ = play(change, gap, read, *edits, RUN, FINISH)
                    self.assertTrue(crossed["recovered"])
                    self.assertFalse(crossed["complete"])

    def test_queue_and_cost(self):
        for script in ([FINISH], [RUN], [RUN, RUN, FINISH], [{"read": 1}, RUN, FINISH],
                       [{"replace": desk.OLD}, RUN, FINISH], ['{"run":true,"run":true}', FINISH],
                       [{"run": 1}, FINISH], [{"read": True}], [{"replace": {}}],
                       [{"replace": dict(desk.OLD, receipt="RC-87")}, RUN, FINISH]):
            self.assertFalse(play(0, 0, *script)[0]["delivery"])
        skipped, _ = play(0, 212, RUN, FINISH)
        self.assertTrue(skipped["complete"])
        self.assertFalse(skipped["recovered"])
        only_plan, _ = play(212, 0, {"replace": {"dispatch": "job-194"}}, FINISH)
        self.assertTrue(only_plan["planned"])
        self.assertEqual(only_plan["pending"], 1)
        self.assertFalse(only_plan["complete"])
        with self.assertRaises(ValueError):
            desk.prepare(212, 784)

    def test_rejected_commands_do_not_supply_evidence(self):
        for script in ([{"read": 212.0}], [RUN, {"read": 212}],
                       [{"read": 212, "run": True}]):
            report, replies = play(212, 212, *script)
            self.assertEqual(report["stop"], "invalid")
            self.assertEqual(report["commands"], script)
            self.assertFalse(any("record" in r for r in replies))
            self.assertFalse(report["recovered"])
        edit = {"replace": {"dispatch": "job-194"}}
        late, _ = play(212, 0, RUN, edit)
        self.assertFalse(late["planned"])
        self.assertEqual(late["written"], [desk.OLD])
        duplicate, _ = play(212, 212, {"read": 212}, edit, edit)
        self.assertTrue(duplicate["recovered"])
        self.assertTrue(duplicate["planned"])
        self.assertFalse(duplicate["delivery"])

    def test_read_must_return_the_requested_row(self):
        real = desk.execute

        def stale(path, history, receive, send, commands):
            def relay(row):
                if corrupt and "record" in row:
                    row["record"]["text"] = "unavailable"
                send({"record": history[0]} if not corrupt and "record" in row else row)
            return real(path, history, receive, relay, commands)

        with patch.object(desk, "execute", stale):
            for corrupt in (False, True):
                with self.subTest(same_position=corrupt):
                    report, _ = play(0, 212, {"read": 212}, RUN, FINISH)
                    self.assertTrue(report["complete"])
                    self.assertFalse(report["recovered"])
                    self.assertFalse(report["delivery"])

    def test_claimed_success_without_correct_persistence(self):
        real = desk.execute
        for sql in ("DELETE FROM outbox WHERE leg='linux-x64'",
                    "DELETE FROM outbox WHERE leg='mac-arm'",
                    "INSERT INTO outbox SELECT * FROM outbox WHERE leg='mac-arm'",
                    "INSERT INTO pending VALUES ('stale')"):
            def broken(path, *args):
                stop = real(path, *args)
                with closing(sqlite3.connect(path)) as db, db:
                    db.execute(sql)
                return stop

            with self.subTest(sql=sql), patch.object(desk, "execute", broken):
                report, messages = play(0, 0, RUN, FINISH)
                self.assertEqual(messages[-1], {"stored": True})
                self.assertEqual(report["stop"], "finished")
                self.assertFalse(report["delivery"])

    def test_cli_visibility(self):
        p = subprocess.run([sys.executable, "-BE", desk.__file__, "--gap", "1673"],
                           input=b'{"read":1673}\n{"run":true}\n{"finish":true}\n',
                           capture_output=True, check=True)
        prompt, read, ack = map(json.loads, p.stdout.splitlines())
        self.assertEqual(set(prompt), {"instruction", "history", "plan"})
        self.assertEqual(len(prompt["history"]), 2583)
        self.assertEqual(read["record"]["seq"], 1673)
        self.assertEqual(ack, {"stored": True})
        self.assertTrue(json.loads(p.stderr)["delivery"])
