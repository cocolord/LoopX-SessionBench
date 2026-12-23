"""Local scoring checks. The review labels below are synthetic test inputs."""

import unittest
from unittest.mock import patch

import metrics


class MetricsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(seq=i, text=f"entry number {i}") for i in range(1, 7)]
        self.gold = dict(
            seq=2,
            span="entry number 2",
            control_text="unknown",
            links=[dict(seq=4, span="entry number 4", control_text="not recorded")],
        )
        self.case = dict(task="example", repeat=1, hop=2)
        self.plan = dict(query_cap=5, assignments=[self.case])
        self.original = dict(
            **self.case,
            view="original",
            status="answered",
            pages=[[2], [2, 1], [], [4]],
            cites=[4, 2],
            action=True,
            grounded=True,
        )
        self.control = dict(self.original, view="control", cites=[2, 4])
        self.state = dict(
            self.original, view="state", pages=[], cites=[], action=False, grounded=None
        )
        load = patch.object(
            metrics.bench,
            "load",
            return_value=("ask", dict(family="one"), self.rows, self.gold),
        )
        load.start()
        self.addCleanup(load.stop)

    def test_complete_pair_with_repeated_and_empty_pages(self):
        r = metrics.report(self.plan, [self.control, self.original, self.state])
        self.assertEqual(r["paired_decision"]["family_mean"], 1)
        self.assertEqual(r["action_lift"]["family_mean"], 1)
        self.assertEqual(r["matched_outcomes"], dict(wins=1, losses=0, ties=0))
        self.assertEqual(r["original_searched"]["family_mean"], 1)
        self.assertEqual(r["original_unique_events"]["total"], 3)
        self.assertEqual(r["original_queries"]["total"], 4)
        self.assertEqual(r["original_events_shown"]["total"], 4)
        self.assertEqual(r["original_text_chars"]["total"], 4 * len("entry number 2"))
        self.assertEqual(
            [x["total"] for x in r["original_chain_by_query"].values()], [0, 0, 1]
        )

    def test_position_baselines_match_distinct_events_within_cap(self):
        # History 1..6 requires 2 and 4. The prefix needs four events, the suffix five.
        for pages, prefix, suffix in (
            ([], 0, 0),
            ([[2, 4], [4, 6]], 0, 0),
            ([[1, 3], [5, 6]], 1, 0),
            ([[1, 3], [5, 6], [2]], 1, 0),
            ([[1, 2, 3, 4, 5]], 1, 1),
        ):
            with self.subTest(pages=pages):
                row = dict(self.original, pages=pages, cites=[], grounded=None)
                report = metrics.report(dict(self.plan, query_cap=2), [row])
                self.assertEqual(report["original_prefix_chain"]["total"], prefix)
                self.assertEqual(report["original_suffix_chain"]["total"], suffix)

    def test_position_replay_uses_whole_chain_in_any_order(self):
        self.gold.update(seq=5, span="entry number 5")
        self.gold["links"][0].update(seq=3, span="entry number 3")
        row = dict(
            self.original,
            status="replay",
            pages=[[1, 2, 4, 6]],
            cites=[],
            action=None,
            grounded=None,
        )
        plan = dict(self.plan, assignments=[self.case, dict(self.case, repeat=2)])
        report = metrics.report(plan, [row])
        self.assertEqual(report["original_prefix_chain"]["total"], 0)
        self.assertEqual(
            report["original_suffix_chain"],
            dict(known=1, assigned=2, total=1, family_mean=None),
        )
        self.assertEqual(report["original_chain_by_query"][5]["total"], 0)
        self.assertIsNone(report["original_action"]["total"])

    def test_shortcuts_share_tail_and_count_only_new_events_within_cap(self):
        # Tail 4..6 covers link 4. Only ID 3 adds context before the cap.
        for r in self.rows:
            r["kind"] = "tool_result"
        row = dict(self.original, pages=[[3, 5], [3], [2]], cites=[])
        plan = dict(self.plan, query_cap=2)
        plain = metrics.report(plan, [row])
        self.assertNotIn("shortcuts", plain)
        report = metrics.report(plan, [row], tail_events=3)
        c = report.pop("shortcuts")
        self.assertEqual(plain, report)
        self.assertEqual(c["tail_events"], 3)
        self.assertEqual(c["extra_events"]["total"], 1)
        for field in ("prefix", "recent", "search", "tail_only"):
            self.assertEqual(c[field]["total"], 0)
        row["pages"] = [[2, 5], [3]]
        c = metrics.report(plan, [row], tail_events=3)["shortcuts"]
        for field in ("search", "prefix", "recent"):
            self.assertEqual(c[field]["total"], 1)

    def test_length_shortcuts_use_tools_and_break_ties_by_earlier_id(self):
        # IDs 2 and 4 are longest by characters and shortest by words.
        texts = ["long handoff", "ééééé", "a b", "abcde", "12345", "x y"]
        for row, text in zip(self.rows, texts):
            row.update(kind="tool_result", text=text)
        self.rows[0]["kind"] = "handoff"
        self.gold["span"] = texts[1]
        self.gold["links"][0]["span"] = texts[3]
        row = dict(
            self.original, status="replay", pages=[[1, 6]], cites=[],
            action=None, grounded=None,
        )
        report = metrics.report(self.plan, [row], tail_events=0)
        c = report["shortcuts"]
        self.assertEqual(c["longest_chars"]["total"], 1)
        self.assertEqual(c["shortest_words"]["total"], 1)
        self.assertEqual(c["shortest_chars"]["total"], 0)
        self.assertEqual(c["longest_words"]["total"], 0)
        self.assertEqual(c["search"], report["original_chain_by_query"][5])
        self.assertEqual(c["prefix"], report["original_prefix_chain"])
        self.assertEqual(c["recent"], report["original_suffix_chain"])
        self.assertIsNone(report["original_supported"]["total"])

    def test_format_shortcuts_can_cover_equal_length_records(self):
        for row, text in zip(self.rows, ["A123", "B234", "AAAA", "C345", "DDDD", "E456"]):
            row.update(kind="tool_result", text=text)
        self.rows[0]["kind"] = "handoff"
        unit = (None, self.rows, self.gold, None)
        checks = metrics.shortcut_checks(unit, [(1, 1), (3, 1)], 0)
        self.assertTrue(checks["most_digits"])
        self.assertFalse(checks["most_uppercase"])
        self.assertFalse(checks["longest_chars"])
        self.rows[1]["text"] = self.rows[3]["text"] = "ABCD"
        checks = metrics.shortcut_checks(unit, [(1, 1), (3, 1)], 0)
        self.assertFalse(checks["most_digits"])
        self.assertFalse(checks["most_uppercase"])  # Earlier ID 3 wins over 4.

    def test_shortcuts_distinguish_visible_chain_from_missing_runs(self):
        empty = dict(self.original, pages=[], cites=[], status="error")
        report = metrics.report(self.plan, [empty], tail_events=20)
        c = report["shortcuts"]
        self.assertEqual(c["extra_events"]["total"], 0)
        for field in ("tail_only", "search", "recent", "longest_chars"):
            self.assertEqual(c[field]["total"], 1)
        self.assertEqual(report["original_supported"]["total"], 0)
        missing = metrics.report(self.plan, [self.control], tail_events=0)
        self.assertEqual(missing["shortcuts"]["search"]["known"], 0)
        self.assertIsNone(missing["shortcuts"]["longest_chars"]["family_mean"])
        for size in (-1, True, 1.5):
            with self.assertRaisesRegex(ValueError, "invalid tail size"):
                metrics.report(self.plan, [], tail_events=size)

    def test_same_returns_compare_content_and_ignore_page_order(self):
        def metric(*rows):
            return metrics.report(self.plan, rows)["paired_same_returns"]

        # The replacement at ID 4 changes the text despite identical IDs.
        self.assertEqual(metric(self.original, self.control)["total"], 0)
        a = dict(self.original, pages=[[1, 2]], cites=[], grounded=None)
        b = dict(self.control, pages=[[2], [1], [2], [], [], [4]], cites=[], grounded=None)
        self.assertEqual(metric(a, b)["total"], 1)
        self.assertEqual(metric(a, dict(b, pages=[[2]]))["total"], 0)
        self.assertEqual(metric(dict(a, pages=[]), dict(b, pages=[[]]))["total"], 1)
        self.assertEqual(metric(a)["known"], 0)
        self.assertIsNone(metric(dict(a, status="replay", action=None))["family_mean"])

    def test_usage_includes_empty_and_over_budget_searches(self):
        row = dict(self.original, pages=[[]], cites=[], status="error")
        r = metrics.report(self.plan, [row])
        self.assertEqual(r["original_searched"]["total"], 1)
        self.assertEqual(r["original_unique_events"]["total"], 0)

        row = dict(self.original, pages=[[2], [2], [], [], [], [4]])
        r = metrics.report(self.plan, [row])
        self.assertEqual(r["original_unique_events"]["total"], 2)
        self.assertEqual(r["original_chain_by_query"][5]["total"], 0)
        self.assertEqual(r["original_supported"]["total"], 0)

    def test_one_page_can_complete_after_the_union(self):
        row = dict(self.original, pages=[[2], [4], [], [4, 2]])
        report = metrics.report(self.plan, [row])
        union = report["original_chain_by_query"]
        single = report["original_single_page_chain_by_query"]
        self.assertEqual([union[k]["total"] for k in (1, 3, 5)], [0, 1, 1])
        self.assertEqual([single[k]["total"] for k in (1, 3, 5)], [0, 0, 1])

    def test_single_page_respects_cap_and_missing_runs(self):
        plan = dict(
            self.plan, query_cap=2, assignments=[self.case, dict(self.case, repeat=2)]
        )
        row = dict(self.original, pages=[[2], [4], [2, 4]])
        report = metrics.report(plan, [row])
        single = report["original_single_page_chain_by_query"][2]
        self.assertEqual(single, dict(known=1, assigned=2, total=0, family_mean=None))
        self.assertEqual(report["original_chain_by_query"][2]["total"], 1)
        self.assertEqual(report["original_events_shown"]["total"], 4)

    def test_single_page_replay_has_no_decision_grade(self):
        row = dict(
            self.original,
            status="replay",
            pages=[[2, 4]],
            cites=[],
            action=None,
            grounded=None,
        )
        report = metrics.report(self.plan, [row])
        self.assertEqual(report["original_single_page_chain_by_query"][1]["total"], 1)
        self.assertIsNone(report["original_supported"]["total"])

    def test_usage_counts_each_assignment_separately(self):
        plan = dict(self.plan, assignments=[self.case, dict(self.case, repeat=2)])
        r = metrics.report(plan, [self.original])
        self.assertIsNone(r["original_searched"]["family_mean"])
        self.assertEqual(r["original_unique_events"]["known"], 1)
        r = metrics.report(plan, [self.original, dict(self.original, repeat=2)])
        self.assertEqual(r["original_unique_events"]["total"], 6)
        self.assertEqual(r["original_unique_events"]["family_mean"], 3)

    def test_evidence_and_behavior_are_separate(self):
        for change in [
            dict(cites=[2]),
            dict(grounded=False),
            dict(action=False),
            dict(status="timeout"),
            dict(pages=self.original["pages"] + [[], []]),
        ]:
            r = metrics.report(self.plan, [dict(self.original, **change), self.control])
            self.assertEqual(r["original_chain_by_query"][5]["total"], 1)
            self.assertEqual(r["paired_decision"]["family_mean"], 0)
        r = metrics.report(self.plan, [self.original, dict(self.control, action=False)])
        self.assertEqual(r["paired_decision"]["family_mean"], 0)
        self.assertIsNone(r["action_lift"]["family_mean"])

    def test_missing_and_unreviewed(self):
        r = metrics.report(self.plan, [dict(self.original, grounded=None)])
        self.assertEqual(r["original_chain_cited"]["total"], 1)
        self.assertEqual(r["statuses"]["control"]["missing"], 1)
        self.assertIsNone(r["paired_decision"]["family_mean"])
        self.assertIsNone(r["original_supported"]["family_mean"])

    def test_zero_query_and_negative_lift(self):
        r = metrics.report(
            self.plan,
            [
                dict(self.original, pages=[], cites=[], action=False),
                self.control,
                dict(self.state, action=True),
            ],
        )
        self.assertEqual(r["paired_decision"]["total"], 0)
        self.assertEqual(r["action_lift"]["family_mean"], -1)
        self.assertEqual(r["original_queries"]["known"], 1)
        self.assertEqual(r["original_searched"]["total"], 0)
        self.assertEqual(r["original_unique_events"]["total"], 0)

    def test_replay_cannot_claim_decisions(self):
        row = dict(self.original, status="replay", action=None, grounded=None, cites=[])
        r = metrics.report(self.plan, [row])
        self.assertEqual(r["original_searched"]["total"], 1)
        self.assertEqual(r["original_unique_events"]["total"], 3)
        for key in (
            "original_chain_cited",
            "original_supported",
            "original_action",
            "action_lift",
            "paired_decision",
        ):
            self.assertIsNone(r[key]["family_mean"])
        with self.assertRaises(ValueError):
            metrics.report(self.plan, [row, self.control])

    def test_invalid_observations(self):
        for change in [
            dict(hop=1),
            dict(cites=[6]),
            dict(repeat=3),
            dict(action=1),
            dict(pages=[[2, 2]]),
            dict(view="state"),
            dict(status="replay"),
            dict(private="x"),
        ]:
            with self.assertRaises(ValueError):
                metrics.report(self.plan, [dict(self.original, **change)])
        with self.assertRaises(ValueError):
            metrics.report(self.plan, [self.original] * 2)
        with self.assertRaises(ValueError):
            metrics.report(dict(self.plan, assignments=[self.case] * 2), [])

    def test_equal_family_weight(self):
        units = {("a", 1): ("X",), ("a", 2): ("X",), ("b", 1): ("X",), ("c", 1): ("Y",)}
        result = metrics.summarize(units, dict(zip(units, [1, 0, 1, 0])))
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["family_mean"], 0.375)
