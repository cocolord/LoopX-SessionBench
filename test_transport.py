"""Offline checks of solver attempts, including retries with no usage."""

import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import urllib.error
from unittest.mock import patch

import acceptance
import flash_solver as solver


def reply():
    return io.BytesIO(
        json.dumps(
            dict(
                model=solver.MODEL,
                choices=[dict(message=dict(content="private output"))],
                usage=dict(
                    unrelated="private metadata",
                    prompt_tokens=7,
                    prompt_cache_hit_tokens=3,
                    prompt_cache_miss_tokens=4,
                    completion_tokens=2,
                ),
            )
        ).encode()
    )


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.events = []
        self.calls = 0

    def solve(self, sequence, recorder=None):
        def fake_http(*args, **kwargs):
            self.calls += 1
            event = next(sequence)
            if isinstance(event, Exception):
                raise event
            return event

        def guest(task, arm, source, receive, send, **kwargs):
            send(dict(instruction="private input"))
            receive()
            return {}

        def record(name, row):
            self.events.append((name, row))

        with (
            patch.object(solver.native, "run", guest),
            patch.object(solver.urllib.request, "urlopen", fake_http),
            patch.object(solver.time, "sleep"),
        ):
            return solver.solve(
                None, "candidate", None, "private key", recorder or record
            )

    def test_request_journal_distinguishes_order_with_equal_counts(self):
        def run(outputs):
            events, bodies = [], []
            calls = [
                dict(
                    id=str(i),
                    function=dict(name="shell", arguments='{"script":"inspect"}'),
                )
                for i in range(2)
            ]
            first = json.load(reply())
            first["choices"][0]["message"] = dict(role="assistant", tool_calls=calls)
            responses = iter([first, TimeoutError(), json.load(reply())])

            def send_http(req, timeout):
                bodies.append(req.data)
                response = next(responses)
                if isinstance(response, Exception):
                    raise response
                return io.BytesIO(json.dumps(response).encode())

            def guest(task, arm, source, receive, send, **kwargs):
                send(dict(instruction="private brief"))
                for output in outputs:
                    self.assertEqual(receive(), "inspect")
                    send(dict(code=0, output=output, truncated=False))
                self.assertIsNone(receive())
                return {}

            with (
                patch.object(solver.native, "run", guest),
                patch.object(solver.urllib.request, "urlopen", send_http),
                patch.object(solver.time, "sleep"),
                patch.object(solver.time, "monotonic", return_value=0),
            ):
                row = solver.solve(
                    None, "free", None, "private key", lambda *e: events.append(e)
                )
            digests = [hashlib.sha256(b).hexdigest() for b in bodies]
            self.assertEqual(bodies[1], bodies[2])
            self.assertNotEqual(bodies[0], bodies[1])
            for kind, event in events:
                if kind in ("attempt", "usage"):
                    self.assertEqual(
                        event["request_sha256"], digests[event["attempt"] - 1]
                    )
            self.assertEqual(
                row["request_trace_sha256"],
                hashlib.sha256("".join(digests).encode("ascii")).hexdigest(),
            )
            self.assertNotIn("private", json.dumps([events, row]))
            return row, events

        def report(row, events):
            with TemporaryDirectory() as root:
                for name, event in events:
                    with (Path(root) / name).open("a") as stream:
                        print(json.dumps(event), file=stream)
                return acceptance.checked_cost(
                    acceptance.metering([row], [2, 1, 4]), [(Path(root) / "result", row)]
                )

        outputs = ["private accept", "private reject"]
        row, events = run(outputs)
        other, swapped = run(reversed(outputs))
        self.assertEqual(acceptance.replay_key(row), acceptance.replay_key(other))
        self.assertNotEqual(row["request_trace_sha256"], other["request_trace_sha256"])
        cost = report(row, events)
        self.assertEqual(cost["rows_without_request_trace"], 0)
        self.assertEqual(cost["journal_mismatches"], 0)
        self.assertEqual(cost["unresolved_attempts"], 1)
        self.assertIsNone(cost["estimated_cost"])
        self.assertEqual(report(row, swapped)["journal_mismatches"], 1)
        mixed = [b if b[0] == "usage" else a for a, b in zip(events, swapped)]
        self.assertEqual(report(row, mixed)["journal_mismatches"], 1)

    def test_same_reply_different_attempts(self):
        for retries in range(4):
            with self.subTest(retries=retries):
                self.events.clear()
                self.calls = 0
                row = self.solve(
                    iter([TimeoutError("private detail")] * retries + [reply()])
                )
                self.assertEqual(self.calls, retries + 1)
                self.assertEqual(
                    [n for n, _ in self.events], ["attempt"] * self.calls + ["usage"]
                )
                attempts = [v["attempt"] for _, v in self.events[:-1]]
                self.assertEqual(attempts, list(range(1, self.calls + 1)))
                self.assertEqual(self.events[-1][1]["attempt"], self.calls)
                self.assertNotIn("private", json.dumps(self.events))
                report = acceptance.metering([row], [2, 1, 4])
                self.assertEqual(report["tokens"]["completion_tokens"], 2)
                self.assertEqual(report["unresolved_attempts"], retries)
                self.assertEqual(
                    report["estimated_cost"], None if retries else 19 / 1e6
                )

    def test_unanswered_attempts_survive_terminal_failure(self):
        with self.assertRaises(TimeoutError):
            self.solve(iter([TimeoutError()] * 4))
        self.assertEqual(self.calls, 4)
        self.assertEqual([n for n, _ in self.events], ["attempt"] * 4)

    def test_nonretryable_error(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.solve(iter([urllib.error.HTTPError("url", 401, "error", {}, None)]))
        self.assertEqual(self.calls, 1)
        self.assertEqual(self.events[0][0], "attempt")

    def test_failed_receipt_write_cannot_send_or_retry(self):
        def broken(*_):
            raise OSError("record failed")

        with self.assertRaises(OSError):
            self.solve(iter([reply()]), broken)
        self.assertEqual(self.calls, 0)

    def test_partial_cost_is_unknown_across_a_panel(self):
        row = self.solve(iter([reply()]))
        retry = dict(row, request_attempts=2)
        for rows in ([row, retry], [retry, row]):
            summary = acceptance.metering(rows, [2, 1, 4])
            self.assertEqual(summary["unresolved_attempts"], 1)
            self.assertIsNone(summary["estimated_cost"])
        for key, value in (
            ("request_attempts", True),
            ("usage_responses", 2),
            ("request_attempts", -1),
            ("usage_responses", None),
        ):
            with self.assertRaises(ValueError):
                acceptance.metering([dict(row, **{key: value})], None)

    def test_legacy_rows_do_not_claim_attempt_coverage(self):
        row = self.solve(iter([reply()]))
        legacy = {"tokens": row["tokens"]}
        summary = acceptance.metering([legacy], [2, 1, 4])
        self.assertEqual(summary["untracked_rows"], 1)
        self.assertEqual(summary["estimated_cost"], 19 / 1e6)
        for key in ("request_attempts", "usage_responses"):
            with self.assertRaises(ValueError):
                acceptance.metering([dict(legacy, **{key: 1})], None)

    def test_deadline_after_lost_reply(self):
        with patch.object(solver.time, "monotonic", side_effect=[0, 1, 2, 5000]):
            row = self.solve(iter([TimeoutError()]))
        self.assertEqual(self.calls, 1)
        self.assertEqual((row["request_attempts"], row["usage_responses"]), (1, 0))
        self.assertIsNone(acceptance.metering([row], [2, 1, 4])["estimated_cost"])

    def test_recording_cannot_extend_the_deadline(self):
        with patch.object(solver.time, "monotonic", side_effect=[0, 1, 5000]):
            row = self.solve(iter([]))
        self.assertEqual(self.calls, 0)
        self.assertEqual([n for n, _ in self.events], ["attempt"])
        self.assertIsNone(acceptance.metering([row], [2, 1, 4])["estimated_cost"])

    def test_missing_tokens_do_not_mask_another_attempt_gap(self):
        row = self.solve(iter([TimeoutError(), reply()]))
        for rows in ([{}, row], [row, {}]):
            summary = acceptance.metering(rows, None)
            self.assertIsNone(summary["tokens"])
            self.assertEqual(summary["untracked_rows"], 1)
            self.assertEqual(summary["unresolved_attempts"], 1)
