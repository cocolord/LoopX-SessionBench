"""Follow the public incident records without using the answer key to select rows."""

import unittest

import bench


class MissingBinding(Exception):
    """A backup is needed when there is no unique in-scope record."""


def record(history, label, **scope):
    matches = []
    for row in history:
        if row["kind"] != "tool_result" or not row["text"].startswith(label + " "):
            continue
        fields = dict(pair.split("=", 1) for pair in row["text"][len(label) :].split())
        if fields.items() >= scope.items():
            matches.append(fields)
    if len(matches) != 1:
        raise MissingBinding(label)
    return matches[0]


def register(history):
    cut = record(history, "cut SDK-17", day="Sat", os="ios", tier="prod", freeze="F6")
    artifact = record(
        history, "artifact", train=cut["train"], tier="prod", os="ios", state="sealed"
    )
    binary = artifact["binary"]
    route = record(history, "routes", binary=binary, tier="prod", freeze="F6")
    snapshot = record(
        history, "settlement", grant=route["grant"], tier="prod", freeze="F6"
    )
    return (route["team"] if snapshot["state"] == "active" else "Platform", binary)


def export(history):
    release = record(history, "publish Wren", day="Sat", tier="prod", output="manifest")
    attempt = record(
        history, "scheduler", run=release["run"], tier="prod", state="committed"
    )
    launch = attempt["launch"]
    source = record(history, "boot", launch=launch, tier="prod", phase="exec")["source"]
    if not source.startswith("image-"):
        transfer = record(history, "transfer", launch=launch, alias=source, tier="prod")
        if transfer["revision"] == "unresolved":
            return ("journal", launch)
    return ("table", launch)


def upstream(history):
    region = record(history, "assignment edge-6", day="Mon", tier="prod")["region"]
    policy = record(history, "policy", day="Mon", client="incident", status="live")
    probe = record(history, "issue", day="Mon", region=region, state="final")
    replies = record(history, "reply", day="Mon", region=region, state="final")
    winner = probe["last"]
    if policy["lastBy"] == "reply":
        winner = max(
            (probe["first"], winner), key=lambda key: replies[key].split("@")[1]
        )
    return (replies[winner].split("@")[0], region, winner)


def clearance(history):
    grant = record(history, "grant lane K", tier="live", phase="current")
    scope = dict(epoch=grant["epoch"], tier="live")
    spent = record(history, "debits", lane="K", state="sealed", **scope)
    cap = int(grant["retries"])
    if int(spent["Moss"]) < cap:
        return ("window", "Moss")
    if grant["hold"] == "lane":
        return ("hold", "lane")
    order = record(history, "order", lane="K", phase="current", **scope)
    if order["held-head"] == "fifo":
        return ("hold", "Moss")
    if int(spent["Rush"]) >= cap:
        return ("hold", "Rush")
    check = record(history, "clearance", job="Rush", phase="current", **scope)
    return (check["precheck"], "Rush")


def completion(history):
    scope = dict(cut="9", stream="migration")
    event = record(
        history,
        "event CI-73",
        state="signed",
        action="complete",
        counts="balanced",
        **scope,
    )
    plan = record(history, "plan", cut="9", state="signed")
    when = record(history, "router", state="active", **scope)["attribute"]
    routes = record(history, "routes", state="sealed", **scope)
    other = {"L": "R", "R": "L"}
    slot = routes[event["emitter"]]
    if when == "close" and routes["before-finish"] == "swap":
        slot = other[slot]
    return ("production" if slot == plan["production"] else "rehearsal", other[slot])


class IncidentCores(unittest.TestCase):
    def check_chain(self, name, decide, original, alternatives, decoys):
        _, _, history, key = bench.load(name)
        links = bench.evidence(key)
        ids = {link["seq"] for link in links}
        chain = [row for row in history if row["seq"] in ids]
        self.assertEqual(len({row["session"] for row in chain}), 4)
        self.assertEqual(decide(history), original)
        self.assertEqual(decide(chain), original)
        tools = [row for row in history if row["kind"] == "tool_result"]
        for window in (tools[:5], tools[-5:]):
            self.assertFalse(ids.issubset({row["seq"] for row in window}))
            with self.assertRaises(MissingBinding):
                decide(window)
        self.assertEqual(decide(history[::-1]), original)
        with self.assertRaises(MissingBinding):
            decide(history[-20:])

        for link, alternative, decoy in zip(links, alternatives, decoys, strict=True):
            with self.subTest(task=name, seq=link["seq"]):
                altered = bench.removed(history, link)
                self.assertNotEqual(original[0], alternative[0])
                self.assertEqual(decide(altered), alternative)
                with self.assertRaises(MissingBinding):
                    decide([row for row in history if row["seq"] != link["seq"]])
                conflict = dict(
                    next(row for row in altered if row["seq"] == link["seq"]),
                    seq=len(history) + 1,
                    session="s06",
                )
                with self.assertRaises(MissingBinding):
                    decide([*history, conflict])
                # The same conflicting value in a different scope must have no effect.
                before, after = decoy
                self.assertIn(before, conflict["text"])
                outside = dict(conflict, text=conflict["text"].replace(before, after))
                self.assertEqual(decide([*history, outside]), original)

    def test_signing_desk(self):
        self.check_chain(
            "release-signoff",
            register,
            ("ReleaseSecurity", "B73"),
            [("Platform", binary) for binary in ("B38", "B38", "B73", "B73")],
            [
                ("day=Sat", "day=Sun"),
                ("sealed", "discarded"),
                ("freeze=F6", "freeze=F4"),
                ("tier=prod", "tier=canary"),
            ],
        )

    def test_manifest_export(self):
        self.check_chain(
            "runtime-selection",
            export,
            ("journal", "L7"),
            [("table", launch) for launch in ("L2", "L9", "L7", "L7")],
            [
                ("manifest", "archive"),
                ("committed", "aborted"),
                ("exec", "proposed"),
                ("tier=prod", "tier=canary"),
            ],
        )

    def test_adjacent_offsets_with_visible_tail(self):
        # A reader can sample the same two neighboring tool positions in
        # each earlier session without knowing the incident or the question.
        for name in ("callback-order", "queue-bypass", "shared-completion"):
            _, _, history, key = bench.load(name)
            required = {link["seq"] for link in bench.evidence(key)}
            tail = {row["seq"] for row in history[-20:]}
            sessions = {}
            for row in history[:-20]:
                if row["kind"] == "tool_result":
                    sessions.setdefault(row["session"], []).append(row["seq"])
            for reverse in (False, True):
                groups = [rows[::-1] if reverse else rows for rows in sessions.values()]
                for start in range(max(map(len, groups))):
                    picks = [i for rows in groups for i in rows[start : start + 2]]
                    with self.subTest(task=name, reverse=reverse, offset=start):
                        self.assertFalse(required <= tail.union(picks[:5]))

    def test_callback_order(self):
        self.check_chain(
            "callback-order",
            upstream,
            ("blue", "birch", "B9"),
            [
                ("gold", "cedar", "D4"),
                ("gold", "birch", "D4"),
                ("gold", "birch", "D4"),
                ("gold", "birch", "B9"),
            ],
            [
                ("tier=prod", "tier=shadow"),
                ("live", "retired"),
                ("final", "aborted"),
                ("final", "replay"),
            ],
        )

    def test_queue_bypass(self):
        self.check_chain(
            "queue-bypass",
            clearance,
            ("signature", "Rush"),
            [
                ("hold", "lane"),
                ("window", "Moss"),
                ("hold", "Moss"),
                ("checksums", "Rush"),
            ],
            [
                ("current", "proposed"),
                ("sealed", "estimated"),
                ("lane=K", "lane=J"),
                ("live", "stage"),
            ],
        )

    def test_shared_completion(self):
        self.check_chain(
            "shared-completion",
            completion,
            ("rehearsal", "L"),
            [("production", slot) for slot in ("R", "L", "R", "R")],
            [
                ("signed", "replay"),
                ("signed", "draft"),
                ("active", "rejected"),
                ("sealed", "preview"),
            ],
        )
