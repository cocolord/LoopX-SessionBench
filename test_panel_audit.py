"""Independent controls for the contributor panel audit."""

from collections import Counter, defaultdict
from itertools import combinations, product
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from audit_decisions import audit_panel


def view(label, values, ids=(11,)):
    return dict(
        target=label,
        ids=list(ids),
        history=[
            dict(seq=11 + 2 * i, session="build", kind="note", text=v)
            for i, v in enumerate(values)
        ],
    )


def run_cli(data, *args):
    return subprocess.run(
        [
            sys.executable,
            Path(__file__).with_name("audit_decisions.py"),
            "--panel-stdin",
            *args,
        ],
        input=data,
        capture_output=True,
        text=True,
    )


class PanelAudit(unittest.TestCase):
    def test_lookup_can_branch_but_fixed_reads_cannot(self):
        rows = [view(v[int(v[0]) + 1], v) for v in product("01", repeat=3)]
        result = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(result["adaptive"], [4, 6, 8, 8, 8])
        self.assertEqual(result["fixed"], [4, 6, 6, 8, 8])
        self.assertEqual(result["citations"]["reusable_pairs"], 16)

    def test_fixed_matches_exhaustive_subsets_on_uneven_panel(self):
        # Repeated columns with different wording supply the same partition.
        rows = [
            view(str((a + b + c + d) % 2), [str(a), str(b), str(c), str(d), str(a + 2)])
            for a, b, c, d in product(range(2), repeat=4)
        ]
        rows.extend([rows[0], view("other", "00002")])
        result = audit_panel(dict(views=rows, withdraw=[]))

        def count(indices):
            buckets = defaultdict(Counter)
            for v in rows:
                key = tuple(v["history"][i]["text"] for i in indices)
                buckets[key][v["target"]] += 1
            return sum(max(c.values()) for c in buckets.values())

        for k in range(5):
            expected = max(map(count, combinations(range(5), k)))
            self.assertEqual(result["fixed"][k], expected)
        self.assertEqual(result["full_history"], 17)
        self.assertEqual(result["controls"]["conflicting"], 2)

    def test_stale_reports_can_reveal_every_action_after_withdrawal(self):
        # Always switching the active build lets a reader invert the old build.
        rows = [view(a, [a, b]) for a, b in (("east", "west"), ("west", "east"))]
        result = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(result["citation_support"]["minimal_views"], 2)
        self.assertEqual(
            result["uncited"], dict(hidden=1, no_history=1, text=2, exported=2)
        )
        rows.extend(view(a, [a, a]) for a in ("east", "west"))
        result = audit_panel(dict(views=rows, withdraw=[[11]]))
        self.assertEqual(result["citation_support"]["minimal_views"], 4)
        self.assertEqual(
            result["uncited"], dict(hidden=1, no_history=2, text=2, exported=2)
        )
        self.assertEqual(result["withdrawals"][0]["together"], 2)

    def test_common_mask_separates_incidental_metadata_from_text(self):
        rows = [
            view("hold", ["failed", "ok", "ready"], (11,)),
            view("hold", ["ok", "failed", "ready"], (13,)),
            view("send", ["ok", "ok", "ready"], (11, 13)),
        ]
        rows[-1]["history"][-1]["session"] = "production"
        for order in (rows, rows[::-1]):
            result = audit_panel(dict(views=order, withdraw=[]))
            self.assertEqual(
                result["uncited"], dict(hidden=2, no_history=2, text=2, exported=3)
            )
        for row in rows:
            row["history"].pop()
        self.assertEqual(
            audit_panel(dict(views=rows, withdraw=[]))["uncited"],
            dict(hidden=2, no_history=2, text=2, exported=2),
        )

    def test_redundant_reports_and_counterfactuals(self):
        rows = [
            view("hold", ["red", "red", "same"], (11, 13)),
            view("send", ["blue", "blue", "same"], (13, 11)),
            view("send", ["blue", "red", "same"], (15,)),
        ]
        data = dict(views=rows, withdraw=[[11, 13], [15, 11]])
        result = audit_panel(data)
        self.assertEqual(
            result["withdrawals"],
            [
                dict(events=2, together=2, individually=[2, 3]),
                dict(events=2, together=2, individually=[3, 2]),
            ],
        )
        self.assertEqual(
            result["citations"],
            dict(
                distinct_sets=2,
                fixed_hits=2,
                metadata_hits=3,
                opposite_pairs=2,
                reusable_pairs=1,
            ),
        )
        # Keep the same two labels but make one fact fully redundant.
        data["views"] = rows[:2]
        group = audit_panel(data)["withdrawals"][0]
        self.assertEqual(group, dict(events=2, together=1, individually=[2, 2]))

    def test_each_citation_needs_its_own_reversal_in_the_same_view(self):
        rows = [
            view(loss if before == after else "hold", [before, loss, after], (11, 13, 15))
            for before, loss, after in product("AB", ("export", "import"), "AB")
        ]
        for order in (rows, rows[::-1]):
            result = audit_panel(dict(views=order, withdraw=[]))
            self.assertEqual(result["controls"]["reversing_positions"], 3)
            # On a mismatched restore, changing the lost capability
            # cannot change the decision to hold.
            self.assertEqual(
                result["citation_reversals"],
                dict(marks=24, witnessed_marks=20, fully_witnessed_views=4),
            )

    def test_reversal_counts_each_side_using_its_own_required_addresses(self):
        rows = [
            view("hold", "ax", (11, 13)),
            view("ship", "bx", (13,)),
            view("ship", "cx", (11,)),
        ]
        # Two alternatives witness the same first mark only once.
        # The second view does not cite the first event.
        self.assertEqual(
            audit_panel(dict(views=rows, withdraw=[]))["citation_reversals"],
            dict(marks=4, witnessed_marks=2, fully_witnessed_views=1),
        )

    def test_invalid_controls_do_not_witness_a_mark(self):
        base = view("ship", "aa")
        for other in [
            view("ship", "ba"),
            view("hold", "aa"),
            view("hold", "bb"),
            view("hold", "ab"),
        ]:
            result = audit_panel(dict(views=[base, other], withdraw=[]))
            self.assertEqual(result["citation_reversals"]["witnessed_marks"], 0)
        for field in ("session", "kind"):
            other = view("hold", "ba")
            other["history"][1][field] = "changed"
            result = audit_panel(dict(views=[base, other], withdraw=[]))
            self.assertEqual(result["citation_reversals"]["witnessed_marks"], 0)

    def test_reversals_can_coexist_with_ambiguous_citations(self):
        # The first row has a reversal at its only citation, but the third
        # row requires a different action with exactly the same cited text.
        rows = [view("go", "aa"), view("wait", "ba"), view("wait", "ab", (13,))]
        for order in (rows, rows[::-1]):
            result = audit_panel(dict(views=order, withdraw=[]))
            self.assertEqual(result["citation_reversals"]["fully_witnessed_views"], 3)
            self.assertEqual(
                result["citation_support"],
                dict(
                    sufficient_views=2, minimal_views=2, alternative_minimal_views=0, single_swap_views=0,
                    ambiguous_views=1, uncontrasted_views=0,
                ),
            )

    def test_support_uses_per_view_addresses_and_requires_contrast(self):
        rows = [
            view("ship" if a == b == "1" else "hold", (a, b), (11, 13))
            for a, b in product("01", repeat=2)
        ]

        def support(data):
            return audit_panel(dict(views=data, withdraw=[]))["citation_support"]

        self.assertEqual(support(rows)["sufficient_views"], 4)
        self.assertEqual(support(rows)["minimal_views"], 1)
        rows[1]["ids"] = [11]
        rows[2]["ids"] = [13]
        for choice in (11, 13):
            rows[0]["ids"] = [choice]
            self.assertEqual(support(rows)["minimal_views"], 4)
        self.assertEqual(
            support(rows[:3]),
            dict(
                sufficient_views=0, minimal_views=0, alternative_minimal_views=0, single_swap_views=0,
                ambiguous_views=0, uncontrasted_views=3,
            ),
        )

    def test_minimal_support_can_have_a_longer_alternative(self):
        # A failed build alone justifies a hold. Two separate site checks
        # can prove the same failure even though neither is enough alone.
        rows = [
            view("hold", "000"),
            view("ship", "101"),
            view("ship", "110"),
        ]
        for order in (rows, rows[::-1]):
            result = audit_panel(dict(views=order, withdraw=[]))
            self.assertEqual(result["citation_support"]["minimal_views"], 3)
            self.assertEqual(result["citation_support"]["alternative_minimal_views"], 3)
            # Ship can use a single site check. Hold needs both.
            self.assertEqual(result["citation_support"]["single_swap_views"], 2)
        # Now the first row can only be distinguished by the build.
        rows.append(view("ship", "100"))
        rows[-1]["history"][1]["session"] = "different"
        result = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(result["citation_support"]["alternative_minimal_views"], 2)
        self.assertEqual(result["citation_support"]["single_swap_views"], 2)
        self.assertEqual(result["citation_reversals"]["fully_witnessed_views"], 0)

    def test_alternative_support_can_overlap_the_reference(self):
        rows = [
            view("deploy", "111", (11, 13)),
            view("hold", "011", (11,)),
            view("hold", "100", (13, 15)),
        ]
        # Only deploy has a minimal reference with an alternative.
        # Both explanations need the first event.
        result = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(result["citation_support"]["minimal_views"], 2)
        self.assertEqual(result["citation_support"]["alternative_minimal_views"], 1)
        self.assertEqual(result["uncited"]["text"], result["uncited"]["no_history"])

    def test_swaps_depend_on_what_the_handoff_requires(self):
        # Both workers can have the same compiler. Reading both receipts
        # then settles the compiler but cannot identify the assigned worker.
        for require_worker, swaps in [(False, 4), (True, 0)]:
            rows = []
            for worker, left, right in product("01", repeat=3):
                compiler = (left, right)[int(worker)]
                label = worker + compiler if require_worker else compiler
                rows.append(view(label, [worker, left, right], (11, 13 if worker == "0" else 15)))
            report = audit_panel(dict(views=rows, withdraw=[]))["citation_support"]
            self.assertEqual(report["minimal_views"], 8)
            self.assertEqual(report["single_swap_views"], swaps)

    def test_single_swap_matches_exhaustive_replacements(self):
        rows = [
            view("go", "0000", (11, 13)),
            view("hold", "1011"),
            view("hold", "0111", (13,)),
            view("hold", "0110", (13, 15)),
        ]
        # Count a view once, even when several replacements work.
        for count in (3, 4):
            panel = rows[:count]
            panel[-1]["history"][1]["session"] = "elsewhere"
            expected = 0
            for row in panel:
                def enough(ids):
                    def projection(v):
                        return [r["text"] for r in v["history"] if r["seq"] in ids]

                    return all(
                        projection(row) != projection(other)
                        for other in panel if other["target"] != row["target"]
                    )

                ids = set(row["ids"])
                if enough(ids) and all(not enough(ids - {i}) for i in ids):
                    expected += any(
                        enough((ids - {i}) | {j})
                        for i in ids for j in {11, 13, 15, 17} - ids
                    )
            report = audit_panel(dict(views=panel, withdraw=[]))["citation_support"]
            self.assertEqual(report["single_swap_views"], expected)

    def test_only_text_can_distinguish_cited_positions(self):
        rows = [view("a", "ax"), view("b", "ax", (13,))]
        rows[1]["history"][0]["session"] = "secret-session"
        rows[1]["history"][1]["kind"] = "secret-kind"
        proc = run_cli(json.dumps(dict(views=rows, withdraw=[])))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("secret", proc.stdout)
        self.assertEqual(json.loads(proc.stdout)["citation_support"]["ambiguous_views"], 2)

    def test_metadata_can_expose_citations_without_exposing_the_decision(self):
        rows = [
            view(label, texts, ids)
            for label, token in [("ship", "x"), ("hold", "z")]
            for texts, ids in [((token, "é"), (11,)), (("é", token), (13,))]
        ]
        result = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(result["metadata"], 2)
        self.assertEqual(result["citations"]["fixed_hits"], 2)
        self.assertEqual(result["citations"]["metadata_hits"], 4)

        # Preserve the distinct texts but remove the UTF-8 length clue.
        for row in rows:
            for event in row["history"]:
                event["text"] = event["text"].replace("é", "y")
        result = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(result["citations"]["metadata_hits"], 2)

    def test_citation_ceiling_counts_views_and_ignores_id_order(self):
        rows = [
            view("a", "ab", (11, 13)),
            view("b", "cd", (13, 11)),
            view("c", "ef", (11,)),
            view("d", "gh", (13,)),
        ]
        rows[-1]["history"][0]["kind"] = "request"
        for order in (rows, rows[::-1]):
            counts = audit_panel(dict(views=order, withdraw=[]))["citations"]
            self.assertEqual(counts["fixed_hits"], 2)
            self.assertEqual(counts["metadata_hits"], 3)

    def test_copying_an_unread_address_breaks_after_a_layout_change(self):
        original = [
            view(action, [action, "live", "copy"], (11, 13))
            for action in ("send", "hold")
        ]
        moved = [
            view(action, [action, "copy", "live"], (15, 11))
            for action in ("send", "hold")
        ]
        # The first event gives the action. Either layout alone permits
        # copying the other citation without opening that record.
        for rows in (original, moved):
            counts = audit_panel(dict(views=rows, withdraw=[]))
            self.assertEqual(counts["action_and_ids"]["adaptive"], [1, 2, 2, 2, 2])

        rows = original + moved
        counts = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(counts["adaptive"], [2, 4, 4, 4, 4])
        combined = counts["action_and_ids"]
        self.assertEqual(combined["adaptive"], [1, 2, 4, 4, 4])
        self.assertEqual(combined["adaptive_with_layout"], combined["adaptive"])

        # Reveal the citation layout by length, keeping both actions balanced.
        for row in moved:
            row["history"][1]["text"] = "draft"
        counts = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(counts["action_and_ids"]["adaptive"], [1, 2, 4, 4, 4])
        self.assertEqual(
            counts["action_and_ids"]["adaptive_with_layout"], [2, 4, 4, 4, 4]
        )

    def test_joint_guess_keeps_multiplicity_and_ignores_citation_order(self):
        rows = [
            view("go", "xy", (11, 13)),
            view("go", "xy", (13, 11)),
            view("go", "xy", (11,)),
            view("no", "xy", (11, 13)),
        ]
        counts = audit_panel(dict(views=rows, withdraw=[]))
        self.assertEqual(counts["adaptive"], [3] * 5)
        self.assertEqual(counts["action_and_ids"]["adaptive"], [2] * 5)

    def test_withdrawal_preserves_remaining_metadata(self):
        rows = [view("yes", ["a", "x"]), view("no", ["b", "x"])]
        rows[1]["history"][1]["session"] = "other"
        result = audit_panel(dict(views=rows, withdraw=[[11], [11, 13]]))
        self.assertEqual([g["together"] for g in result["withdrawals"]], [2, 1])

    def test_cli_stays_aggregate_and_rejects_invalid_input(self):
        rows = [view("private-choice", ["private-text"]), view("hold", ["other"])]
        data = dict(views=rows, withdraw=[[11]])
        raw = json.dumps(data)
        proc = run_cli(raw)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout), audit_panel(data))
        self.assertNotIn("private", proc.stdout + proc.stderr)
        for bad in (raw[:-1], raw.replace('"ids":', '"ids": [], "ids":', 1)):
            proc = run_cli(bad)
            self.assertNotEqual(proc.returncode, 0)
            self.assertNotIn("private", proc.stdout + proc.stderr)
        self.assertNotEqual(run_cli(raw, "--limit", "5").returncode, 0)

    def test_tail_distinguishes_reading_from_layout_leakage(self):
        rows = [
            view("restore", ["old", "ready"]),
            view("pause", ["new", "ready"]),
            view("pause", ["longer", "ready"]),
            view("restore", ["new", "error"]),
        ]
        data = dict(views=rows, withdraw=[[11]])
        original = audit_panel(data)
        for order in (rows, rows[::-1]):
            report = audit_panel(
                dict(data, views=order), tail_tokens=1, encode=str.split
            )
            tail = report.pop("tail_bounds")
            self.assertEqual(tail["correct"], 3)
            self.assertEqual(tail["with_layout"], 3)
            self.assertEqual(tail["events"], [1, 1])
            pairs = report["controls"]
            self.assertEqual(pairs["changed_target"], 3)
            # Same global ceiling, yet file shape distinguishes one more pair.
            self.assertEqual(pairs.pop("same_tail"), 2)
            self.assertEqual(pairs.pop("same_tail_and_layout"), 1)
            self.assertEqual(pairs.pop("nonempty_same_tail_and_layout"), 1)
            self.assertEqual(report, original)
        both = audit_panel(data, tail_tokens=2, encode=str.split)
        self.assertEqual(both["tail_bounds"]["correct"], 4)
        self.assertEqual(both["controls"]["same_tail"], 0)

    def test_only_the_reversing_pair_needs_a_visible_window(self):
        def audit(first, second, expected):
            rows = [
                view("A", ["blue", first]),
                view("B", ["gold", first]),
                view("A", ["blue", second]),
                view("A", ["gold", second]),
            ]
            result = audit_panel(
                dict(views=rows, withdraw=[]), tail_tokens=1, encode=str.split
            )
            self.assertEqual(result["tail_bounds"]["events"], [0, 1])
            counts = result["controls"]
            self.assertEqual(counts["same_tail_and_layout"], 1)
            self.assertEqual(counts.pop("nonempty_same_tail_and_layout"), expected)
            return result

        # Same lengths and aggregate bounds, different pair with a visible tail.
        self.assertEqual(audit("one two", "testing", 0), audit("testing", "one two", 1))

    def test_hidden_text_does_not_make_every_pair_a_reversal(self):
        base = view("private-choice", ["red", "too long"])
        for other in [
            view("hold", ["red", "too long"]),  # conflicting labels
            view("hold", ["tan", "also long"]),  # two changes
            view("private-choice", ["tan", "too long"]),  # unchanged target
        ]:
            data = dict(views=[base, other], withdraw=[])
            report = audit_panel(data, tail_tokens=1, encode=str.split)
            self.assertEqual(report["tail_bounds"]["events"], [0, 0])
            self.assertEqual(report["controls"]["same_tail"], 0)
            self.assertNotIn("private", str(report))
        other = view("hold", ["tan", "too long"])
        other["history"][0]["session"] = "elsewhere"
        data = dict(views=[base, other], withdraw=[])
        report = audit_panel(data, tail_tokens=1, encode=str.split)
        self.assertEqual(report["controls"]["same_tail"], 0)
        for kwargs in [dict(tail_tokens=1), dict(tail_tokens=0, encode=str.split)]:
            with self.assertRaises(ValueError):
                audit_panel(data, **kwargs)

    def test_panel_cli_combines_flags_and_reports_counts_only(self):
        rows = [
            view("private-choice", ["private-A", "green"]),
            view("hold", ["private-B", "green"]),
        ]
        # Keep the default test suite offline and free of optional dependencies.
        tokenizer = Mock()
        tokenizer.get_encoding.return_value.encode_ordinary = str.split
        path = str(Path(__file__).with_name("audit_decisions.py"))
        args = [path, "--panel-stdin", "--tail-tokens", "1"]
        data = json.dumps(dict(views=rows, withdraw=[]))
        out = io.StringIO()
        with (
            patch.dict(sys.modules, tiktoken=tokenizer),
            patch.object(sys, "argv", args),
            patch.object(sys, "stdin", io.StringIO(data)),
            patch.object(sys, "stdout", out),
            self.assertRaises(SystemExit) as exit_status,
        ):
            runpy.run_path(path, run_name="__main__")
        self.assertEqual(exit_status.exception.code, 0)
        tokenizer.get_encoding.assert_called_once_with("o200k_base")
        self.assertNotIn("private", out.getvalue())
        report = json.loads(out.getvalue())
        self.assertEqual(report["tail_bounds"]["tokenizer"], "o200k_base")
        self.assertEqual(report["controls"]["same_tail_and_layout"], 1)

    def test_panel_cli_still_rejects_public_options_and_invalid_tail(self):
        for args in [("--public-handoffs",), ("--tail-tokens", "0")]:
            proc = run_cli("private", *args)
            self.assertEqual(proc.returncode, 2)
            self.assertNotIn("private", proc.stdout + proc.stderr)

    def test_bad_keys_or_masks_are_never_silently_ignored(self):
        one = view("a", ["red", "green"])
        two = view("b", ["green", "red"])
        for wrong in ([], [False], [11, 11], [1], [13.0], "11"):
            with self.assertRaises(ValueError):
                audit_panel(dict(views=[one, dict(two, ids=wrong)], withdraw=[]))
            with self.assertRaises(ValueError):
                audit_panel(dict(views=[one, two], withdraw=[wrong]))
        with self.assertRaises(ValueError):
            audit_panel(dict(views=[one, two], withdraw=[[11, 13], [13, 11]]))
        with self.assertRaises(ValueError):
            audit_panel(dict(views=[one, view("b", ["green"])], withdraw=[]))
