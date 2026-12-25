"""Structural exposure can change even if a selector never reads the question."""

import json
import unittest

import bench
from audit_shortcuts import audit


def rows(*texts):
    return [
        dict(seq=i, kind="tool_result", text=text) for i, text in enumerate(texts, 1)
    ]


class Exposure(unittest.TestCase):
    def test_replacement_can_expose_or_hide_a_slot(self):
        history = rows("same", "x", "private sample")
        gold = dict(seq=2, control_text="long replacement text")
        original = json.dumps(history)
        result = audit(history, gold, budget=1)
        probe = result["controls"][0]
        self.assertIn("shortest_chars", result["original_complete"])
        self.assertIn("shortest_chars", probe["lost"])
        self.assertIn("longest_chars", probe["gained"])
        self.assertIn("longest_chars", probe["control_complete"])
        self.assertNotIn("private sample", json.dumps(result))
        self.assertNotIn("replacement text", json.dumps(result))
        self.assertEqual(json.dumps(history), original)

    def test_slot_change_does_not_imply_chain(self):
        gold = dict(seq=2, control_text="longer", links=[dict(seq=3, control_text="b")])
        history = rows("other", "a", "b")
        full = audit(history, gold, budget=1)
        a, b = full["controls"]
        self.assertIn("longest_chars", a["gained"])
        self.assertFalse(a["control_complete"])
        self.assertFalse(b["lost"] or b["gained"])
        result = audit(history, gold, budget=1, tail=1)
        a, b = result["controls"]
        self.assertIn("longest_chars", a["control_complete"])
        self.assertTrue(b["in_tail"])
        self.assertEqual(result["original_complete"], b["control_complete"])
        self.assertIn("recent", b["control_complete"])
        self.assertFalse(b["lost"] or b["gained"])

    def test_short_history_and_bad_budgets(self):
        history = rows("x")
        mark = dict(seq=1, control_text="y")
        self.assertIn("prefix", audit(history, mark)["original_complete"])
        result = audit(history, mark, tail=20)
        self.assertTrue(result["tail_only"])
        self.assertEqual(result["tail_events"], 1)
        self.assertFalse(result["original_complete"])
        self.assertFalse(result["controls"][0]["control_complete"])
        for args in [dict(tail=-1), dict(budget=0), dict(tail=True), dict(budget=True)]:
            with self.assertRaises(ValueError):
                audit(history, mark, **args)

    def test_core_pairs_resist_fixed_probes(self):
        for name in ("residual-signing-core", "retrieval-rollout-core"):
            _, _, history, gold = bench.load(name)
            for tail in (0, 20):
                with self.subTest(name=name, tail=tail):
                    result = audit(history, gold, tail=tail)
                    self.assertFalse(result["tail_only"])
                    self.assertFalse(result["original_complete"])
                    self.assertEqual(len(result["controls"]), 5)
                    for control in result["controls"]:
                        self.assertFalse(control["control_complete"], control)
                        self.assertFalse(control["gained"] or control["lost"], control)
