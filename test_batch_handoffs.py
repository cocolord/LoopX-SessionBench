"""Check the archived joins independently of retrieval order and judgment text."""

import json
import re
import tempfile
import unittest
from pathlib import Path

import bench


class Unresolved(Exception):
    pass


def fields(history, header):
    rows = [
        row["text"].split("\n", 1)[1]
        for row in history
        if row["kind"] == "tool_result" and row["text"].startswith(header + "\n")
    ]
    if len(rows) != 1:
        raise Unresolved(header)
    return dict(re.findall(r"(\w+)=([\w,/-]+)", rows[0]))


def telemetry(history):
    boot = fields(history, "relay boot | cycle 42 | live | sealed")
    dispatch = fields(history, "Board archive | tide cycle 42 | 12:00 | North Pier")
    index = fields(
        history, "Clock reconciliation | cycle 42 | live | signed noon index"
    )
    receipt = fields(history, "Receipt audit | cycle 42 | live | sealed noon capture")
    ticket = dispatch[boot["active"]]
    slot = index[ticket]
    action = {"scale": "validation", "empty": "egress"}
    return action[receipt[slot]], ticket, slot


def geometry(history):
    drawing = fields(history, "Map approval | drawing B | Upper Hall | signed")
    directory = fields(history, "Build B | gallery import | Upper Hall | batch blue")
    mount = fields(history, "Solver mount | Walk B | blue | committed")
    positions = fields(history, "Mesh audit | blue | upper | sealed")
    mesh = directory[mount["slot"]]
    if positions[mesh] == drawing["reference"]:
        return "importer", mesh
    if positions[mesh] == drawing["proposed"]:
        return "solver", mesh
    raise Unresolved(mesh)


class BatchHandoffs(unittest.TestCase):
    def check_views(self, name, decide, expected, alternates):
        _, _, history, key = bench.load(name)
        links = bench.evidence(key)
        ids = {link["seq"] for link in links}
        excerpt = [row for row in history if row["seq"] in ids]
        self.assertEqual(len({row["session"] for row in excerpt}), 4)
        self.assertEqual(decide(history), expected)
        self.assertEqual(decide(excerpt), expected)
        self.assertEqual(decide(history[::-1]), expected)
        with self.assertRaises(Unresolved):
            decide(history[-20:])
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        for hop, (link, alternative) in enumerate(
            zip(links, alternates, strict=True), 1
        ):
            with self.subTest(task=name, seq=link["seq"]):
                packet = Path(scratch.name) / str(hop)
                bench.challenge(name, packet, hop)
                views = {
                    role: json.loads((packet / f"{label}.json").read_text())["history"]
                    for label, role in json.loads(
                        (packet / "key.json").read_text()
                    ).items()
                }
                self.assertEqual(views["original"], history)
                changed = views["control"]
                self.assertEqual(
                    [a["seq"] for a, b in zip(history, changed, strict=True) if a != b],
                    [link["seq"]],
                )
                # Field widths and separators alone must not reveal the view.
                index = link["seq"] - 1
                self.assertEqual(
                    re.sub(r"\w", "_", history[index]["text"]),
                    re.sub(r"\w", "_", changed[index]["text"]),
                )
                self.assertEqual(decide(changed), alternative)
                self.assertNotEqual(alternative[0], expected[0])
                with self.assertRaises(Unresolved):
                    decide([row for row in history if row["seq"] != link["seq"]])
                conflict = changed[link["seq"] - 1]
                with self.assertRaises(Unresolved):
                    decide([*history, conflict])
                unrelated = dict(conflict, text="Training copy | " + conflict["text"])
                self.assertEqual(decide([*history, unrelated]), expected)

    def test_active_feed(self):
        self.check_views(
            "harbour-reading",
            telemetry,
            ("validation", "Q17", "F8"),
            [("egress", ticket, "F3") for ticket in ("Q71", "Q71", "Q17")]
            + [("egress", "Q17", "F8")],
        )

    def test_loaded_geometry(self):
        self.check_views(
            "gallery-walk",
            geometry,
            ("importer", "M4"),
            [("solver", mesh) for mesh in ("M9", "M4", "M9", "M4")],
        )
