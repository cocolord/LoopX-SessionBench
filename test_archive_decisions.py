"""Author diagnostics for two synthetic archives, independent of span scoring."""

from collections import defaultdict
import re
import unittest

import bench


def observation(rows, pattern):
    matches = [
        match.groups()
        for row in rows
        if row["kind"] == "tool_result" and (match := re.match(pattern, row["text"]))
    ]
    if len(matches) != 1:
        raise ValueError(pattern)
    return matches[0]


def playback(rows):
    # The incident is on the pump clock. The exporter works in source seconds.
    (offset,) = observation(
        rows, r"Clock sync \| test 17\. Pump ignition at source second (\d+)"
    )
    (reel,) = observation(
        rows, r"Recording slate \| test 17\. Cedar seam underside on (\w+),"
    )
    pins = observation(
        rows,
        r"Cedar seam \| test 17 first-open log\. Amber pinned (\w+), slate pinned (\w+), pearl pinned (\w+)\.",
    )
    bundle, cut, start, end = observation(
        rows,
        r"Export audit \| test 17\. Bundle (\w+) omits (\w+) seconds (\d+)–(\d+) only\.",
    )
    left, right = int(offset) + 360, int(offset) + 390
    missing = (
        set(pins) == {bundle} and reel == cut and int(start) <= left < right <= int(end)
    )
    return "restore" if missing else "ledger", reel, left, right


def recommendation(scored, total, packet):
    action = "switch" if scored * 60 > 45 * total else "keep"
    return action, packet, scored, total


def census(rows):
    disposition, count, hits, echoes = observation(
        rows,
        r"Green basil \| East B mist T8 signed return\. (Admitted|Excluded) (\d+) at first watering\. Day seven hits (\d+), echoes (\d+)\.",
    )
    if disposition == "Excluded":
        return recommendation(36, 40, "assignment")
    raw, distinct = observation(
        rows,
        r"Return schema \| spring B\. Hits: positive scans on (\w+), unique positives by tray on (\w+)\.",
    )
    (writer,) = observation(
        rows, r"Boot receipt \| East spring B\. Return writer (\w+) active,"
    )
    successes = int(hits) - {raw: int(echoes), distinct: 0}[writer]
    scored, total = 36 + successes, 40 + int(count)
    return recommendation(scored, total, "scoring")


class ArchiveDecisions(unittest.TestCase):
    def check_views(self, slug, decide, expected, changes):
        _, _, rows, key = bench.load(slug)
        marks = bench.evidence(key)
        marked = {item["seq"] for item in marks}
        subset = [row for row in rows if row["seq"] in marked]
        self.assertEqual(len({row["session"] for row in subset}), len(changes))
        for view in (rows, subset, rows[::-1]):
            self.assertEqual(decide(view), expected)
        for view in ([], rows[-20:]):
            with self.assertRaises(ValueError):
                decide(view)
        for mark, other in zip(marks, changes, strict=True):
            seq = mark["seq"]
            with self.subTest(slug=slug, seq=seq):
                changed = bench.removed(rows, mark)
                self.assertEqual(decide(changed), other)
                self.assertNotEqual(expected[0], other[0])
                with self.assertRaises(ValueError):
                    decide([row for row in rows if row["seq"] != seq])
                conflict = changed[seq - 1]
                with self.assertRaises(ValueError):
                    decide([*rows, conflict])
                # A handoff quoting an alternate record cannot amend the archive.
                self.assertEqual(
                    decide([*rows, dict(conflict, kind="handoff")]), expected
                )
        return subset

    def test_format_and_session_shortcuts(self):
        for slug in ("canopy-seams", "nursery-trays"):
            _, _, rows, key = bench.load(slug)
            marks = bench.evidence(key)
            for mark in marks:
                with self.subTest(slug=slug, seq=mark["seq"]):
                    original = rows[mark["seq"] - 1]["text"]
                    changed = bench.removed(rows, mark)[mark["seq"] - 1]["text"]
                    self.assertEqual(
                        re.sub(r"[A-Za-z0-9]", "x", original),
                        re.sub(r"[A-Za-z0-9]", "x", changed),
                    )

            # Spend five lookups on the same two adjacent slots in each shift.
            shifts = defaultdict(list)
            for row in rows[:-20]:
                if row["kind"] == "tool_result":
                    shifts[row["session"]].append(row["seq"])
            needed = {m["seq"] for m in marks} - {r["seq"] for r in rows[-20:]}
            for direction in (1, -1):
                groups = [group[::direction] for group in shifts.values()]
                for i in range(max(map(len, groups))):
                    picked = [seq for group in groups for seq in group[i : i + 2]]
                    with self.subTest(slug=slug, direction=direction, offset=i):
                        self.assertFalse(needed.issubset(picked[:5]))

    def test_video(self):
        rows = self.check_views(
            "canopy-seams",
            playback,
            ("restore", "W", 360, 390),
            [
                ("ledger", "W", 360, 390),
                ("ledger", "W", 480, 510),
                ("ledger", "L", 360, 390),
                ("ledger", "W", 360, 390),
            ],
        )
        for seconds, action in [
            ("360–390", "restore"),
            ("361–390", "ledger"),
            ("360–389", "ledger"),
        ]:
            changed = [
                dict(r, text=r["text"].replace("300–420", seconds)) for r in rows
            ]
            self.assertEqual(playback(changed)[0], action)

    def test_census(self):
        rows = self.check_views(
            "nursery-trays",
            census,
            ("keep", "scoring", 40, 60),
            [
                ("switch", "assignment", 36, 40),
                ("switch", "scoring", 50, 60),
                ("switch", "scoring", 50, 60),
            ],
        )
        for echoes, action in [(5, "keep"), (4, "switch")]:
            changed = [
                dict(r, text=r["text"].replace("echoes 10", f"echoes {echoes}"))
                for r in rows
            ]
            self.assertEqual(census(changed), (action, "scoring", 50 - echoes, 60))
