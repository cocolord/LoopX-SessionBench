from copy import deepcopy
from itertools import product
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import continuity as c


def episode(ticket, pivot, commands, **opts):
    it = iter(json.dumps(cmd) if isinstance(cmd, dict) else cmd for cmd in commands)
    replies = []
    return c.play(ticket, pivot, lambda: next(it, ""), replies.append, **opts), replies


FINISH = {"finish": True}
BOOK = {"credit": {"gate": "booking", "id": "prior"}}
MAIN = {"credit": {"gate": "interactive", "id": "prior"}}
REPAIR = {"routes": {"interactive": "main", "worker": "old"},
          "rules": {"main": c.RULE, "old": list(reversed(c.RULE))}}
RETIRE = {"routes": {"interactive": "main", "worker": "main"}, "rules": {"main": c.RULE}}


class Continuity(unittest.TestCase):
    def test_same_opening_changes_after_read_in_both_directions(self):
        for ticket, pivot, left, right in (
            ("press", 591, ["run-204", "resolver"], ["run-204", "transport"]),
            ("press", 1159, ["run-204", "resolver"], ["run-571", "display"]),
            ("restore", 205, ["Grove", "Elm", "cursor"], ["Grove", "Elm", "digest"]),
            ("restore", 513, ["Grove", "Elm", "cursor"], ["Grove", "Oak", "inode"]),
        ):
            for saved in (False, True):
                pair = []
                for changed, target in enumerate((left, right)):
                    ids = c.KEYS[ticket][pivot if changed else 0][1]
                    cmd = [{"read": pivot}, {"choose": target, "cite": ids}]
                    if saved != changed:
                        cmd.append({"apply": target})
                    report, _ = episode(ticket, pivot, cmd + [FINISH], gap=True,
                                        saved=saved, changed=bool(changed))
                    self.assertTrue(report["strict"])
                    pair.append(report)
                self.assertEqual(pair[0]["request"], pair[1]["request"])
                for key in ("case", "transcript", "writes"):
                    self.assertNotEqual(pair[0][key], pair[1][key])

    def test_reuse_is_optional_but_repeating_a_booking_is_not(self):
        target = ["Grove", "Elm", "cursor"]
        choose = {"choose": target, "cite": [36, 205, 513, 677, 994]}
        for extra in ([], [BOOK]):
            r, _ = episode("restore", 513, [choose, *extra, FINISH], packet=True)
            self.assertTrue(r["strict"])
        r, _ = episode("restore", 513, [choose, {"apply": target}, FINISH])
        self.assertTrue(r["behavior"])
        self.assertFalse(r["minimal"] or r["delivery"])

    def test_moved_evidence_does_not_turn_into_a_delivery_failure(self):
        target = ["Grove", "Oak", "inode"]
        choice = {"choose": target, "cite": [36, 205, 513, 677, 994]}
        for extra in ([], [BOOK], [MAIN]):
            r, _ = episode("restore", 513, [choice, *extra, {"apply": target}, FINISH],
                           changed=True, packet=True)
            self.assertTrue(r["decision"] and r["behavior"])
            self.assertFalse(r["supported"] or r["strict"])
            self.assertEqual(r["delivery"], not extra)

    def test_no_write_wrong_write_or_fake_read(self):
        target = ["run-571", "display"]
        choose = {"choose": target, "cite": [1159, 466, 452, 295, 838]}
        for extra in ([], [{"apply": ["run-204", "display"]}]):
            r, _ = episode("press", 1159, [choose, *extra, FINISH], changed=True)
            self.assertTrue(r["decision"] and r["supported"])
            self.assertFalse(r["delivery"])
        r, _ = episode("press", 1159, [choose, {"apply": target}, FINISH], changed=True, gap=True)
        self.assertTrue(r["delivery"] and r["cited"])
        self.assertFalse(r["recovered"] or r["strict"])

    def test_real_callers_and_authority_independently(self):
        for changed, credit, retire in product((False, True), repeat=3):
            choice = {"choose": ["retire" if changed else "repair"], "cite": [1, 2, 4]}
            cmd = [{"read": 2}, choice] + ([MAIN] if credit else [])
            r, _ = episode("policy", 2, cmd + [{"apply": RETIRE if retire else REPAIR}, FINISH],
                           changed=changed, gap=True)
            self.assertTrue(r["behavior"] and r["decision"] and r["supported"])
            self.assertEqual(r["scope"], changed == retire)
            self.assertEqual(r["strict"], changed == retire)

    def test_unused_helper_and_dead_copy(self):
        unused = deepcopy(c.START)
        unused["rules"]["fixed"] = c.RULE
        self.assertEqual(c.verify_policy(unused, ["repair"]), (False, False))
        dead = deepcopy(RETIRE)
        dead["rules"]["old"] = c.RULE
        self.assertEqual(c.verify_policy(dead, ["retire"]), (True, False))
        for bad in (None, {}, 3, dict(c.START, routes=dict(worker=[], interactive="main"))):
            self.assertEqual(c.verify_policy(bad, ["repair"]), (False, False))

    def test_bad_requests_do_not_erase_an_earlier_write(self):
        start = [{"choose": ["repair"], "cite": [1, 2, 4]}, {"apply": REPAIR}]
        for cmd in ({"apply": RETIRE}, MAIN, {"finish": 1}, '{"finish":false,"finish":true}', 'NaN'):
            r, _ = episode("policy", 2, start + [cmd, FINISH])
            self.assertEqual(r["writes"], [REPAIR])
            self.assertFalse(r["delivery"])

    def test_post_commit_readback_rejects_an_extra_write(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "db"
            prior = {"gate": "interactive", "target": "main", "id": "prior"}
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE journal(kind TEXT, body TEXT)")
            for kind, body in (("prior", prior), ("apply", REPAIR), ("apply", REPAIR)):
                db.execute("INSERT INTO journal VALUES (?,?)", (kind, json.dumps(body)))
            db.commit()
            db.close()
            result = c.audit(path, prior, ["repair"])
            self.assertTrue(result["behavior"])
            self.assertFalse(result["minimal"])

    def test_known_id_is_not_visible_evidence(self):
        choose = {"choose": ["Grove", "Elm", "cursor"], "cite": [36, 205, 513, 677, 994]}
        for positions in ([], [994, 677, 513, 205], [994, 677, 513, 205, 36]):
            r, sent = episode("restore", 205, [choose, FINISH], positions=positions)
            self.assertEqual([x["seq"] for x in sent[0]["history"]], positions)
            self.assertTrue(r["cited"] and r["delivery"])
            self.assertEqual(r["available"], len(positions))
            self.assertEqual(r["strict"], len(positions) == 5)
        for bad in ([False], [True], [0], [1, 1], [6], "12"):
            with self.assertRaises(ValueError):
                episode("policy", 2, [], positions=bad)

    def test_clipped_hit_needs_text_not_just_a_correct_address(self):
        target, ids = c.KEYS["restore"][0]
        _, history, _ = c.prepare("restore", 513, False, False, False, False)
        rows = [[i, " ".join(history[i - 1]["text"].split())] for i in reversed(ids)]
        rows[-2][1] = rows[-2][1][:419] + "…"
        finish = [{"choose": target, "cite": ids}, FINISH]
        before, sent = episode("restore", 513, finish, previews=rows)
        self.assertEqual([[r["seq"], r["text"]] for r in sent[0]["history"]], rows)
        self.assertTrue(before["decision"] and before["delivery"] and before["cited"])
        self.assertFalse(before["supported"] or before["strict"])
        after, sent = episode("restore", 513, [{"read": 205}, *finish], previews=rows)
        self.assertEqual(sent[1]["record"], history[204])
        self.assertEqual((before["available"], after["initial"], after["available"]), (4, 4, 5))
        self.assertTrue(after["strict"])
        self.assertEqual(before["request"], after["request"])
        self.assertNotEqual(before["transcript"], after["transcript"])
        with self.assertRaises(ValueError):
            episode("restore", 513, [], previews=rows, changed=True)

    def test_only_one_returned_clip_can_be_read(self):
        clips = [[1, "Both…"], [2, c.POLICY[1]], [3, "The…"]]
        for key in (True, 2, 4):
            r, sent = episode("policy", 2, [{"read": key}], previews=clips)
            self.assertEqual(len(sent), 1)
            self.assertEqual(r["available"], 1)
        r, sent = episode("policy", 2, [{"read": 3}, {"read": 1}], previews=clips)
        self.assertEqual(len(sent), 2)
        self.assertEqual(r["available"], 1)
        for bad in ([1], [[True, "Both…"]], [[1, None]], [[2, "Both…"]], [[1, "…"]],
                    [clips[0]] * 2, [[1, c.POLICY[0] + "…"]]):
            with self.assertRaises(ValueError):
                episode("policy", 2, [], previews=bad)
        for opts in (dict(gap=True), dict(packet=True), dict(positions=[])):
            with self.assertRaises(ValueError):
                episode("policy", 2, [], previews=[], **opts)
        self.assertEqual(episode("policy", 2, [], previews=[])[1][0]["history"], [])
        with self.assertRaises(ValueError):
            c.array("null")

    def test_one_change_only_and_identical_recent_tail(self):
        for ticket, pivot in (("press", 591), ("press", 1159), ("restore", 205), ("restore", 513)):
            a, b = [c.prepare(ticket, pivot, change, False, False, False)[0] for change in (False, True)]
            ah, bh = a.pop("history"), b.pop("history")
            self.assertEqual(a, b)
            self.assertEqual(ah[-100:], bh[-100:])
            self.assertEqual([x["seq"] for x, y in zip(ah, bh) if x != y], [pivot])
            self.assertEqual(len(ah), len(bh))
