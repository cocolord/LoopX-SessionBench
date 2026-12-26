import io
import json
import unittest
from contextlib import redirect_stdout
from unittest.mock import Mock, patch

import bench
import metrics


class Panels(unittest.TestCase):
    def setUp(self):
        self.name = "poster-index"
        self.ask, self.task, self.h, self.gold = bench.load(self.name)
        self.trail = dict(
            panel="long",
            preserved="older release scope",
            changes="new names",
            competing_seq=8,
            reversal="coverage extended",
        )

    def meta(self, **overrides):
        return bench.metadata(
            json.dumps(dict(self.task, trajectory=self.trail | overrides))
        )

    def test_native_attestation_and_private_fields(self):
        self.assertEqual(bench.panel(self.task), "core")
        native = dict(
            panel="native",
            redistribution="cleared",
            redaction="aliases and path removal",
        )
        self.assertEqual(bench.panel(self.meta(**native)), "native")
        for bad in [
            dict(panel="native"),
            native | dict(redistribution="pending"),
            dict(panel="unknown"),
            dict(competing_seq=True),
            dict(competing_seq=10000),
            dict(changes="https://example.org"),
            dict(preserved=""),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.meta(**bad)

    def test_mark_distances_are_chronological(self):
        result = bench.token_distances(
            [{"text": s} for s in ("aaa", "bb", "c", "dddd")], [3, 1], list
        )
        self.assertEqual(
            (
                result["tokens"],
                result["tokens_after_first"],
                result["tokens_after_last"],
            ),
            (10, 7, 4),
        )

    def test_evidence_window_excludes_background_and_keeps_zero_gaps(self):
        history = [{"text": s} for s in ("pre", "ab", "c", "def", "gh", "i", "tail")]
        # The primary mark comes last in time. Adjacent marks have no gap.
        result = bench.token_distances(history, [6, 2, 3], list)
        self.assertEqual(result["evidence_window_tokens"], 9)
        self.assertEqual(result["tokens_between_marks"], [0, 5])
        single = bench.token_distances(history, [4], list)
        self.assertEqual(single["evidence_window_tokens"], 3)
        self.assertEqual(single["tokens_between_marks"], [])

    def test_equal_depth_can_hide_different_evidence_spacing(self):
        history = [{"text": s} for s in ("a", "b", "x" * 100, "c", "d")]
        early = bench.token_distances(history, [1, 2, 5], list)
        late = bench.token_distances(history, [1, 4, 5], list)
        for key in (
            "tokens",
            "tokens_after_first",
            "tokens_after_last",
            "evidence_window_tokens",
        ):
            self.assertEqual(early[key], late[key])
        self.assertEqual(early["tokens_between_marks"], [0, 101])
        self.assertEqual(late["tokens_between_marks"], [101, 0])

    def test_long_gate_and_competitor(self):
        with patch(
            "bench.metadata", return_value=self.meta(competing_seq=self.gold["seq"])
        ):
            with self.assertRaisesRegex(ValueError, "competitor"):
                bench.load(self.name)
        with (
            patch("bench.metadata", return_value=self.meta()),
            patch.dict("sys.modules", {"tiktoken": Mock()}),
            patch(
                "bench.token_distances", return_value=dict(tokens_after_first=131072)
            ),
        ):
            with self.assertRaisesRegex(ValueError, "last 100"):
                bench.check(self.name, tokens=True)
        with patch.dict("sys.modules", {"tiktoken": Mock()}):
            with patch(
                "bench.token_distances", return_value=dict(tokens_after_first=131071)
            ):
                with self.assertRaisesRegex(ValueError, "128 Ki"):
                    bench.check("residual-signing-long", tokens=True)
            with (
                patch(
                    "bench.token_distances",
                    return_value=dict(tokens_after_first=131072),
                ),
                redirect_stdout(io.StringIO()),
            ):
                bench.check("residual-signing-long", tokens=True)

    def test_comparison_keeps_variant_ranks_but_has_no_pooled_mean(self):
        views = [(self.ask, t, self.h, self.gold) for t in (self.task, self.meta())]
        with patch("bench.load", side_effect=views):
            report = bench.compare(["a", "b"])
        self.assertIsNone(report["summary"])
        self.assertEqual(set(report["by_panel"]), {"core", "long"})
        self.assertEqual(report["by_panel"]["long"]["literal"]["n"], 1)
        self.assertEqual(set(report["rank_at_5"]), {"a", "b"})

    def test_no_pooling_across_panels(self):
        assignments = [dict(task=n, repeat=1, hop=1) for n in ("a", "b")]
        with patch(
            "bench.load",
            side_effect=[
                (self.ask, t, self.h, self.gold) for t in (self.task, self.meta())
            ],
        ):
            with self.assertRaisesRegex(ValueError, "separately"):
                metrics.prepare(dict(query_cap=5, assignments=assignments))
