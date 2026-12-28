"""Offline capability check. Never score these modified public histories."""

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
import unittest

import native


def fixture(task):
    """Change only the dispatch record between two otherwise identical views."""
    history = list(
        map(json.loads, (task / "environment/history.jsonl").read_text().splitlines())
    )
    if len(history) < 100 or history[0]["session"] == history[-1]["session"]:
        raise ValueError("choose a public export spanning multiple sessions")
    digest = native.view_digest(task)

    def label(role, i=0):
        return role + hashlib.sha256(f"{digest}:{role}:{i}".encode()).hexdigest()[:12]

    ticket = label("ticket")
    routes = [label("build", i) for i in range(2)]
    receipts = [label("proof", i) for i in range(2)]
    for i, (route, proof) in enumerate(zip(routes, receipts)):
        history[1 + i * (len(history) // 3)]["text"] = f"{route} cleared {proof}"
    for route, proof in zip(routes, receipts):
        history[-1]["text"] = f"{ticket} selects {route}"
        yield ticket, route, proof, "".join(json.dumps(row) + "\n" for row in history)


@contextmanager
def overlay(base, history):
    """Give file readers and projected providers the very same public input."""
    if not re.fullmatch("[0-9a-f]{12}", base.name):
        raise ValueError("expected a public Docker view")
    with TemporaryDirectory() as tmp:
        task = Path(tmp) / ("probe-" + secrets.token_hex(8))
        env = task / "environment"
        env.mkdir(parents=True)
        (env / "history.jsonl").write_text(history)
        (env / "history.jsonl").chmod(0o644)
        (env / "paths.json").write_text("[]")
        (task / "instruction.md").write_text("Check the release dispatch.")
        (env / "Dockerfile").write_text(
            f"FROM sessionbench-local:{base.name}\nCOPY history.jsonl /input/history.jsonl\n"
        )
        tag = "sessionbench-local:" + task.name
        native.docker("image", "inspect", "sessionbench-local:" + base.name)
        native.docker("build", "--network=none", "--pull=false", "-t", tag, str(env))
        try:
            yield task
        finally:
            native.docker("image", "rm", tag)


def lookup(arm, term):
    if not re.fullmatch("(?:ticket|build)[0-9a-f]{12}", term):
        raise ValueError("unexpected lookup key")
    if arm == "sess":
        return (
            "sess '" + json.dumps(dict(operation="search", query=term, limit=10)) + "'"
        )
    if arm == "obelisk":
        return f"obelisk --search {term} --limit 10 --context-limit 0"
    if arm in ("free", "state"):
        return f"grep -F {term} /input/history.jsonl"
    return f"recall {term}"


def linked_proofs(route, text):
    # A broad search may return the other build too. Only count a bound proof.
    return set(
        re.findall(rf"\b{re.escape(route)} cleared (proof[0-9a-f]{{12}})\b", text)
    )


def follow(task, ticket, arm, source=None):
    """Choose the second command using only text returned by the first."""
    replies = []
    route = None

    def receive():
        nonlocal route
        if len(replies) == 1:
            return "wc -c </input/history.jsonl; command -v sess obelisk recall || true"
        if len(replies) == 2:
            return lookup(arm, ticket)
        if len(replies) == 3 and replies[2]["code"] == 0:
            hits = set(
                re.findall(
                    rf"\b{ticket} selects (build[0-9a-f]{{12}})\b", replies[2]["output"]
                )
            )
            if len(hits) == 1:
                route = hits.pop()
                return lookup(arm, route)
        return None

    row = native.run(task, arm, source, receive, replies.append)
    observations = (
        [
            linked_proofs(route, reply["output"]) if reply["code"] == 0 else set()
            for reply in replies[2:]
        ]
        if route
        else []
    )
    return row, replies, route, observations


def probe_module(base, module):
    """A non-scoring diagnostic for modules accepting a bare search term."""
    reports = []
    outputs = []
    for ticket, expected_route, expected, history in fixture(base):
        with overlay(base, history) as task:
            row, replies, route, observed = follow(task, ticket, "candidate", module)
            first = replies[2] if len(replies) > 2 else None
            usable = first is not None and first["code"] == 0
            outputs.append(first["output"] if usable else None)
            matches = route == expected_route if usable else None
            reports.append(
                dict(
                    view=row["view"],
                    module=row["sha256"],
                    interface_ok=row["interface_ok"],
                    calls=row["tool_calls"],
                    errors=row["tool_errors"],
                    timed_out=row["timed_out"],
                    seconds=row["seconds"],
                    clipped=any(m["truncated"] for m in replies[2:]),
                    dispatch_matches=matches,
                    selected_proof=[
                        bool(matches) and hits == {expected} for hits in observed
                    ],
                )
            )
    left, right = reports
    if left["module"] != right["module"]:
        raise ValueError("module changed between views")
    same = None if None in outputs else outputs[0] == outputs[1]
    for report in reports:
        yield dict(report, same_ticket_output=same)


class Access(unittest.TestCase):
    def test_join_by_selected_build(self):
        a = "build000000000001 cleared proof000000000011"
        b = "build000000000002 cleared proof000000000022"
        route = "build000000000002"
        self.assertEqual(linked_proofs(route, a), set())
        self.assertEqual(linked_proofs(route, a + "\n" + b), {"proof000000000022"})
        self.assertEqual(
            len(linked_proofs(route, b + "\n" + b.replace("022", "033"))), 2
        )

    def test_dispatch_and_proof_are_separate(self):
        from contextlib import nullcontext
        from unittest.mock import patch

        ticket = "ticket000000000001"
        a, b = "build000000000001", "build000000000002"
        x, y = "proof000000000011", "proof000000000022"
        views = [(ticket, a, x, "left"), (ticket, b, y, "right")]

        def probe(first, second, code=0, follow_code=0, changed=False):
            def run(task, arm, source, receive, send):
                def reply(output, status=0):
                    send(dict(output=output, code=status, truncated=False))

                send({})
                self.assertIn("wc -c", receive())
                reply("")
                self.assertEqual(receive(), "recall " + ticket)
                reply(first if task == "left" else second, code)
                command = receive()
                if command:
                    self.assertEqual(command, "recall " + b)
                    # The left view's expected receipt is falsely attached to B.
                    reply(b + " cleared " + (x if task == "left" else y), follow_code)
                    self.assertIsNone(receive())
                return dict(
                    view=task,
                    sha256=task if changed else "fixed",
                    interface_ok=True,
                    tool_calls=1 + bool(command),
                    tool_errors=int(bool(code)),
                    timed_out=False,
                    seconds=1,
                )

            with (
                patch(__name__ + ".fixture", return_value=views),
                patch(
                    __name__ + ".overlay", side_effect=lambda _, view: nullcontext(view)
                ),
                patch.object(native, "run", side_effect=run),
            ):
                return list(probe_module(None, None))

        answer = ticket + " selects " + b
        left, right = probe(answer, answer)
        self.assertTrue(left["same_ticket_output"])
        self.assertFalse(left["dispatch_matches"])
        self.assertEqual(left["selected_proof"], [False, False])
        self.assertTrue(right["dispatch_matches"])
        self.assertEqual(right["selected_proof"], [False, True])
        ambiguous = answer + " " + ticket + " selects " + a
        left, right = probe(ambiguous, "score 2")
        self.assertFalse(left["same_ticket_output"])
        for report in (left, right):
            self.assertFalse(report["dispatch_matches"])
            self.assertEqual(report["selected_proof"], [])
        with self.assertRaisesRegex(ValueError, "module changed"):
            probe(answer, answer, changed=True)
        _, failed = probe(answer, answer, follow_code=1)
        self.assertEqual(failed["selected_proof"], [False, False])
        for report in probe(answer, answer, code=1):
            self.assertIsNone(report["same_ticket_output"])
            self.assertIsNone(report["dispatch_matches"])

    def test_reject_untrusted_lookup(self):
        for term in ("build", "build0123456789ab more", "ticket0123456789ab\n"):
            with self.assertRaises(ValueError):
                lookup("sess", term)

    @unittest.skipUnless(
        os.getenv("SESSIONBENCH_NATIVE_TASK"), "requires public Docker export"
    )
    def test_result_driven_lookup(self):
        base = Path(os.environ["SESSIONBENCH_NATIVE_TASK"])
        arms = {
            "sess": Path(os.environ["SESSIONBENCH_LOOPX"]),
            "obelisk": Path(os.environ["SESSIONBENCH_OBELISK_PACKAGE"]),
            "bm25": None,
            "free": None,
            "state": None,
        }
        outcomes = set()
        for ticket, expected_route, expected, history in fixture(base):
            outcomes.add(expected)
            with overlay(base, history) as task:
                for arm, source in arms.items():
                    with self.subTest(arm=arm, view=len(outcomes)):
                        row, replies, route, observed = follow(
                            task, ticket, arm, source
                        )
                        self.assertTrue(row["invalid"])
                        raw, *tools = replies[1]["output"].splitlines()
                        self.assertEqual(int(raw) > 0, arm == "free")
                        self.assertEqual(
                            [Path(t).name for t in tools],
                            {
                                "sess": ["sess"],
                                "obelisk": ["obelisk"],
                                "bm25": ["recall"],
                            }.get(arm, []),
                        )
                        self.assertFalse(row["timed_out"])
                        if arm == "state":
                            self.assertEqual(row["calls"], 2)
                            self.assertEqual(replies[2]["code"], 1)
                            self.assertEqual(replies[2]["output"], "")
                            self.assertFalse(observed)
                        else:
                            self.assertEqual(
                                [m["code"] for m in replies[1:]], [0, 0, 0]
                            )
                            self.assertEqual(row["calls"], 3)
                            self.assertNotIn(expected, replies[2]["output"])
                            self.assertEqual(route, expected_route)
                            self.assertEqual(observed, [set(), {expected}])
                # Unscored provider readiness probes are never solver use.
                unused = native.run(task, "bm25", None, lambda: None, lambda _: None)
                self.assertTrue(unused["interface_ok"])
                self.assertEqual((unused["calls"], unused["tool_calls"]), (0, 0))
                self.assertTrue(unused["invalid"])
        self.assertEqual(len(outcomes), 2)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("module", type=Path)
    args = parser.parse_args()
    print(json.dumps(list(probe_module(args.task, args.module)), indent=2))
