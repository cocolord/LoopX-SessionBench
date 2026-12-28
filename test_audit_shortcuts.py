"""Structural exposure can change even if a selector never reads the question."""

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import bench
from audit_shortcuts import (
    audit,
    filter_costs,
    instruction_terms,
    main,
    select,
    session_lookup,
)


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

    def test_same_selector_must_survive_every_replacement(self):
        history = rows("abc", "a", "abcde")
        mark = dict(seq=2, control_text="abcdef")
        result = audit(history, mark, budget=1, sweep=True)
        self.assertEqual(result["original_first_budget"]["shortest_chars"], 1)
        self.assertEqual(result["controls"][0]["first_budget"]["longest_chars"], 1)
        self.assertEqual(result["all_views_first_budget"], {"middle": 1})
        wider = audit(history, mark, budget=4, sweep=True)
        self.assertEqual(wider["all_views_first_budget"]["shortest_chars"], 3)
        self.assertEqual(wider["all_views_first_budget"]["recent"], 2)
        visible = audit(history, mark, budget=4, tail=2, sweep=True)
        self.assertTrue(visible["tail_only"])
        self.assertEqual(visible["all_views_first_budget"], {})

    def test_whole_json_tool_records_in_both_orders(self):
        history = rows(
            '  {"build":"old"}  ',
            '{"receipt":1} trailing',
            '["misleading"]',
            "true",
            "42",
            '"string"',
            "[broken]",
            "prefix {}",
            "[]\n{}",
            "[" * 2000 + "?" + "]" * 2000,
            '[{"nested":null}]',
            '{"build":"current"}',
        )
        history[2]["kind"] = "note"
        ranked = select(history, 2)
        self.assertEqual(ranked["json_containers"], [1, 11])
        self.assertEqual(ranked["recent_json_containers"], [12, 11])

    def test_json_chain_with_a_competing_tool_record(self):
        history = rows("code", "{}", "[1]", "code", "[]", "code", "[2]")
        mark = dict(seq=3, control_text="[]", links=[dict(seq=7, control_text="{}")])
        report = audit(history, mark, budget=4, sweep=True)
        stable = report["all_views_first_budget"]
        self.assertEqual(stable["json_containers"], 4)
        self.assertEqual(stable["recent_json_containers"], 3)
        visible = audit(history, mark, budget=4, tail=1, sweep=True)
        self.assertEqual(visible["all_views_first_budget"]["json_containers"], 2)

    def test_json_shortcut_lost_in_control_or_in_tail(self):
        history = rows("{}", "source", "[]", '{"trial":1}', "source")
        mark = dict(seq=3, control_text="receipt unavailable")
        report = audit(history, mark, budget=3, sweep=True)
        self.assertEqual(report["original_first_budget"]["json_containers"], 2)
        self.assertIn("recent_json_containers", report["controls"][0]["lost"])
        self.assertNotIn("json_containers", report["all_views_first_budget"])
        visible = audit(history, mark, budget=3, tail=3, sweep=True)
        self.assertTrue(visible["tail_only"])
        self.assertFalse(visible["controls"][0]["lost"])

    def test_sweep_matches_individual_budgets(self):
        history = rows("AA", "BB", "nothing", "C3", "C3", "12", "22")
        history[2]["kind"] = "note"
        mark = dict(seq=2, control_text="1234", links=[dict(seq=5, control_text="x")])
        for tail in range(5):
            sweep = audit(history, mark, budget=8, tail=tail, sweep=True)
            for budget in range(1, 9):
                fixed = audit(history, mark, budget=budget, tail=tail)
                expected = set(fixed["original_complete"])
                for probe in fixed["controls"]:
                    expected.intersection_update(probe["control_complete"])
                got = {
                    k
                    for k, rank in sweep["all_views_first_budget"].items()
                    if rank <= budget
                }
                self.assertEqual(got, expected, (tail, budget))
                end = len(history) - tail
                start = max(0, end // 2 - budget // 2)
                middle = {r["seq"] for r in history[:end][start : start + budget]}
                required = {i for i in (2, 5) if i <= end}
                self.assertEqual("middle" in got, bool(required) and required <= middle)


class FilterCosts(unittest.TestCase):
    def test_fixed_prefix_counts_all_kinds_and_edits_independently(self):
        history = rows(" LOG old", "LOG α", "log β", "LOG longer", "unrelated")
        history[1]["kind"] = "note"
        gold = dict(
            seq=4, control_text="other", links=[dict(seq=3, control_text="LOG 新")]
        )
        before = json.dumps([history, gold])
        calls = []

        def encode(text):
            calls.append(text)
            return text.split()

        result = filter_costs(history, gold, starts_with="LOG ", encode=encode)
        # Recompute views from scratch, including the control that gains a slot.
        for report, index, replacement, keep, hits in (
            (result["original"], None, "", [2, 4], 1),
            (result["controls"][0], 4, "other", [2], 0),
            (result["controls"][1], 3, "LOG 新", [2, 3, 4], 2),
        ):
            texts = [replacement if r["seq"] == index else r["text"] for r in history]
            for key, ids in (("scanned", range(1, 6)), ("retained", keep)):
                selected = [texts[i - 1] for i in ids]
                self.assertEqual(
                    report[key],
                    dict(
                        events=len(selected),
                        text_bytes=len("".join(selected).encode()),
                        tokens=sum(len(t.split()) for t in selected),
                    ),
                )
            self.assertEqual(report["covered"], hits)
            self.assertEqual(report["complete"], hits == 2)
        self.assertEqual(len(calls), 7)
        self.assertEqual(json.dumps([history, gold]), before)
        self.assertNotIn("LOG", json.dumps(result))

    def test_json_filter_uses_full_tool_records_and_keeps_zero_counts(self):
        history = rows("{}", "true", "[] rest", '  ["é"]')
        history[0]["kind"] = "note"
        mark = dict(seq=4, control_text="missing")
        result = filter_costs(history, mark)
        self.assertEqual(result["original"]["retained"], dict(events=1, text_bytes=8))
        self.assertTrue(result["original"]["complete"])
        (control,) = result["controls"]
        self.assertEqual(control["retained"], dict(events=0, text_bytes=0))
        self.assertFalse(control["complete"])
        self.assertNotIn("tokens", control["scanned"])

    def test_prefix_cannot_be_blank(self):
        for prefix in ["", " \t"]:
            with self.assertRaisesRegex(ValueError, "nonblank"):
                filter_costs(
                    rows("x"), dict(seq=1, control_text="y"), starts_with=prefix
                )

    def test_opt_in_does_not_change_existing_tail_or_budget(self):
        def invoke(*args):
            argv = ["audit_shortcuts.py", "harbour-reading", "--sweep", *args]
            with patch("sys.argv", argv), redirect_stdout(StringIO()) as output:
                main()
            return json.loads(output.getvalue())

        filtered = invoke("--filter-costs", "--budget", "1", "--tail-events", "20")
        report = filtered.pop("full_history_filter")
        self.assertEqual(filtered, invoke("--budget", "1", "--tail-events", "20"))
        self.assertEqual(report, invoke("--filter-costs")["full_history_filter"])

        extra = invoke("--session-lookup", "--tail-events", "20")
        self.assertIn("applicable", extra.pop("session_lookup"))
        self.assertEqual(extra, invoke("--tail-events", "20"))

        extra = invoke("--instruction-terms", "--tail-events", "20")
        counts = extra.pop("instruction_terms")
        self.assertEqual(extra, invoke("--tail-events", "20"))
        self.assertEqual(counts, invoke("--instruction-terms")["instruction_terms"])


class InstructionTerms(unittest.TestCase):
    def test_cannot_pick_different_terms_on_each_replacement(self):
        history = rows("amber slate", "slate amber")
        gold = dict(
            seq=1, control_text="slate", links=[dict(seq=2, control_text="amber")]
        )
        result = instruction_terms("AMBER amber slate 1234 ___ no", history, gold, 2)
        self.assertEqual(result["candidates"], 2)
        for method in ("literal", "bm25"):
            self.assertEqual(
                result[method],
                dict(
                    original_terms=2,
                    all_views_terms=0,
                    min_all_views_budget=None,
                ),
            )
        self.assertNotIn("amber", json.dumps(result))

    def test_boundary_changes_count_and_later_distractor_costs_one_slot(self):
        history = rows("spruce", "spruce", "sprucelab")
        gold = dict(
            seq=1, control_text="spruce", links=[dict(seq=2, control_text="spruces")]
        )
        result = instruction_terms("spruce", history, gold, 2)
        self.assertEqual(result["literal"]["original_terms"], 0)
        self.assertEqual(result["bm25"]["original_terms"], 1)
        self.assertEqual(result["bm25"]["all_views_terms"], 0)
        wider = instruction_terms("spruce", history, gold, 3)
        self.assertEqual(wider["literal"]["min_all_views_budget"], 3)
        self.assertEqual(wider["literal"]["all_views_terms"], 1)

    def test_minimum_budget_includes_the_worst_replacement(self):
        history = rows("wheel wheel wheel", "wheel")
        mark = dict(seq=1, control_text="wheel")
        small = instruction_terms("wheel", history, mark, 1)["bm25"]
        self.assertEqual(small["original_terms"], 1)
        self.assertEqual(small["all_views_terms"], 0)
        wide = instruction_terms("wheel", history, mark, 2)["bm25"]
        self.assertEqual(wide["min_all_views_budget"], 2)

    def test_unicode_empty_and_invalid_budget(self):
        history = rows("Straße")
        mark = dict(seq=1, control_text="STRASSE")
        for b in (0, -1, True):
            with self.assertRaises(ValueError):
                instruction_terms("strasse", history, mark, b)
        self.assertEqual(instruction_terms("abc", history, mark, 1)["candidates"], 0)
        result = instruction_terms("STRASSE", history, mark, 1)
        self.assertEqual(result["literal"]["all_views_terms"], 1)
        self.assertEqual(result["bm25"]["all_views_terms"], 1)


class SessionLookup(unittest.TestCase):
    def test_noncontiguous_session_and_reselection_per_view(self):
        history = rows("run_check a_b", "run_check", "run_check a_b", "a_b", "other")
        for row, session in zip(history, "ababb"):
            row["session"] = session
        gold = dict(seq=1, control_text="a_b", links=[dict(seq=2, control_text="x")])
        before = json.dumps(history)
        result = session_lookup(history, gold)
        short = result["original"]["short"]
        self.assertEqual(short["seed_covered"], 1)
        self.assertEqual(short["retained"], 3)
        self.assertEqual(short["text_bytes"], 35)
        self.assertEqual(short["inspected"], 5)
        self.assertTrue(short["complete"])
        self.assertFalse(result["original"]["tail"]["lookup"])
        first, second = result["controls"]
        self.assertTrue(first["short"]["lookup"])
        self.assertEqual(first["short"]["covered"], 1)
        self.assertFalse(second["short"]["complete"])
        self.assertNotIn("run_check", json.dumps(result))
        self.assertEqual(before, json.dumps(history))

    def test_repetition_across_records_and_whole_identifier_tie_break(self):
        history = rows("z_z a_a q_long q_long", "z_z a_a", "a_a_x", "a_a", "z_z")
        for row, session in zip(history, "aabbb"):
            row["session"] = session
        result = session_lookup(history, dict(seq=4, control_text="a_a_x"))
        self.assertTrue(result["original"]["short"]["complete"])
        self.assertEqual(result["original"]["short"]["retained"], 3)
        self.assertFalse(result["controls"][0]["short"]["complete"])

    def test_limit_ties_and_missing_match(self):
        def run(a, b):
            history = rows(*(["a_b"] * (a + b)))
            for row in history:
                row["session"] = "s" if row["seq"] <= a else "t"
            return session_lookup(history, dict(seq=a + b, control_text="c_d"))

        self.assertEqual(run(3, 3)["reason"], "tied_shortest")
        self.assertEqual(run(21, 22)["reason"], "over_limit")
        self.assertFalse(run(1, 3)["original"]["short"]["lookup"])
        short = run(20, 21)["original"]["short"]
        self.assertEqual(short["retained"], 40)
        self.assertEqual(short["inspected"], 40)
        self.assertFalse(short["complete"])
