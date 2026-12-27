"""Offline operator observations, independent of grading and tool counters."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import flash_solver as solver


class ShellOverlap(unittest.TestCase):
    def test_only_one_complete_rendering_per_shell(self):
        records = [
            {"text": value}
            for value in (
                "first\nline",
                "first  line",
                '二 "quotes"',
                "three four",
                " ",
            )
        ]
        for ascii_only in (False, True):
            outputs = [
                "begin first line",
                "three",
                "four",
                json.dumps(records[2], ensure_ascii=ascii_only),
                "first line again",
                "three four",
            ]
            self.assertEqual(
                solver.shell_overlap(
                    records, records + [{"text": "three four five"}], outputs, [3, 4, 5]
                ),
                dict(
                    distinct_texts=3,
                    cumulative=[1, 2, 2],
                    unique_texts=1,
                    cumulative_unique=[0, 1, 1],
                    unanswered_shells=1,
                ),
            )

    def test_observe_only_outputs_followed_by_a_reply(self):
        # Neither a guess in the initial prompt nor an assistant echo is a shell.
        def guest(task, arm, source, receive, send, **options):
            send(dict(instruction="prompt secret"))
            for i in range(3):
                self.assertEqual(receive(), str(i))
                send(dict(code=0, output=f"secret {i}", truncated=i == 1))
            self.assertIsNone(receive())
            return dict(arm=arm)

        def response(key, messages, deadline, *, before_send, final):
            self.assertNotIn("cumulative", json.dumps(messages))
            before_send(0)
            n = sum(m["role"] == "tool" for m in messages)
            if n == 3:
                return None
            calls = [
                dict(
                    id=str(i),
                    function=dict(
                        name="shell", arguments=json.dumps(dict(script=str(i)))
                    ),
                )
                for i in ([0, 1] if n == 0 else [2])
            ]
            return dict(
                model=solver.MODEL,
                usage=dict(
                    prompt_tokens=1,
                    completion_tokens=1,
                    prompt_cache_hit_tokens=0,
                    prompt_cache_miss_tokens=1,
                ),
                choices=[
                    dict(
                        message=dict(
                            role="assistant", content="echo secret", tool_calls=calls
                        )
                    )
                ],
            )

        with (
            TemporaryDirectory() as root,
            patch.object(solver.native, "run", guest),
            patch.object(solver, "request", response),
        ):
            task = Path(root)
            (task / "tests").mkdir()
            (task / "environment").mkdir()
            (task / "tests/key.json").write_text('{"ids":[1,2,3,4,5]}')
            (task / "environment/history.jsonl").write_text(
                "".join(
                    json.dumps(dict(seq=i, text=s)) + "\n"
                    for i, s in enumerate(
                        [
                            "secret 0",
                            "secret 1",
                            "secret 2",
                            "prompt secret",
                            "echo secret",
                        ],
                        1,
                    )
                )
            )
            overlap = {}
            events = []
            args = task, "evidence", None, None, lambda e, r: events.append(r)
            before = solver.solve(*args)
            after = solver.solve(*args, on_overlap=overlap.update)
            self.assertEqual(before, after)
            self.assertEqual(
                overlap,
                dict(
                    distinct_texts=5,
                    cumulative=[2],
                    unique_texts=5,
                    cumulative_unique=[2],
                    unanswered_shells=1,
                ),
            )
            self.assertNotIn("secret", json.dumps([events, overlap, after]))

            # An unavailable post-run audit cannot drop an otherwise valid receipt.
            (task / "tests/key.json").unlink()
            missing = {}
            self.assertEqual(before, solver.solve(*args, on_overlap=missing.update))
            self.assertEqual(missing, {"unavailable": True})
