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
            before_send(0, "a" * 64)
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

    def test_submission_uses_the_reply_that_chose_the_shell_batch(self):
        # Three shells in two responses. The last output can still inform
        # the final data reply, but cannot inform the preceding shell export.
        native = solver.native
        with TemporaryDirectory() as root:
            task = Path(root)
            (task / "tests").mkdir()
            (task / "environment").mkdir()
            (task / "tests/key.json").write_text('{"ids":[1,2,3,4,5]}')
            (task / "instruction.md").write_text(
                next(iter(native.executable.CASES.values())).instruction()
            )
            (task / "environment/history.jsonl").write_text(
                "".join(
                    json.dumps(dict(seq=i, text=f"record {i}")) + "\n"
                    for i in range(1, 6)
                )
            )

            def reply(key, messages, deadline, *, before_send, final):
                before_send(0, "a" * 64)
                count = sum(m["role"] == "tool" for m in messages)
                calls = [
                    dict(
                        id=str(i),
                        function=dict(name="shell", arguments='{"script":"run"}'),
                    )
                    for i in {0: [1, 2], 2: [3], 3: []}[count]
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
                                role="assistant",
                                tool_calls=calls,
                                content=answer if final else "",
                            )
                        )
                    ],
                )

            def execute(*args, **kwargs):
                return native.subprocess.CompletedProcess(
                    args, 0, next(outputs, b""), b""
                )

            a, b = b"[1]", b"[2]"
            for exports, answer, expected in [
                ([b"", a, a], "null", 0),
                ([a, a, b], "null", 1),
                ([a, b"", b""], "null", None),
                ([a, a, a], "[1]", 2),
            ]:
                outputs = iter([b"record 1", b"record 2", b"record 3"])
                overlap = {}
                with (
                    self.subTest(exports=exports, answer=answer),
                    patch.object(native, "budget", return_value=(3, 300)),
                    patch.object(native, "start", return_value="guest"),
                    patch.object(native, "attach_candidate", return_value="a" * 64),
                    patch.object(native, "docker", return_value=b""),
                    patch.object(native, "setup_records", return_value=[]),
                    patch.object(native, "solver_records", return_value=[]),
                    patch.object(native, "collect", side_effect=exports),
                    patch.object(native.subprocess, "run", side_effect=execute),
                    patch.object(solver, "request", side_effect=reply),
                ):
                    result = solver.solve(
                        task,
                        "evidence",
                        None,
                        None,
                        lambda *_: None,
                        on_overlap=overlap.update,
                    )
                    self.assertEqual(overlap["cumulative"], [2, 3])
                    self.assertEqual(overlap["submission_batches"], expected)
                    self.assertNotIn("submission_batches", result)
                    self.assertNotIn("submission_overlap", result)
                    if expected is None:
                        self.assertNotIn("submission_overlap", overlap)
                    else:
                        matched = [0, 2, 3][expected]
                        cited = int(matched > 0)
                        self.assertEqual(
                            overlap["submission_overlap"],
                            dict(
                                matched_cited=cited,
                                matched_uncited=matched - cited,
                                unmatched_cited=1 - cited,
                                unmatched_uncited=4 - matched + cited,
                                excluded_references=0,
                                other_ids=0,
                            ),
                        )

    def test_same_totals_different_reference_overlap(self):
        refs = [
            dict(seq=i, text=text)
            for i, text in enumerate(["note", "other", "alert", "done", " "], 1)
        ]
        history = refs + [dict(seq=6, text="old alert")]

        def observe(first):
            return solver.shell_overlap(
                refs,
                history,
                [first, "note other done", "alert"],
                [1, 2],
                batches=1,
                cited=[1, 3, 6],
            )

        left, right = observe("note alert"), observe("other alert")
        a, b = left.pop("submission_overlap"), right.pop("submission_overlap")
        self.assertEqual(left, right)
        self.assertEqual(
            a,
            dict(
                matched_cited=1,
                matched_uncited=0,
                unmatched_cited=0,
                unmatched_uncited=2,
                excluded_references=2,
                other_ids=1,
            ),
        )
        self.assertEqual(
            b,
            dict(
                matched_cited=0,
                matched_uncited=1,
                unmatched_cited=1,
                unmatched_uncited=1,
                excluded_references=2,
                other_ids=1,
            ),
        )

    def test_shortlist_is_diagnostic_even_for_partial_repair_citations(self):
        result = dict(arm="free", evidence=False)
        raw = b'{"files":{}, "gate":{"target":"t","evidence":[8,2]}}'
        self.assertEqual(solver.submitted_ids(result, raw), [8, 2])
        self.assertIsNone(solver.submitted_ids(dict(result, invalid=True), raw))
        for item in (b"true", b"8", b"0", b"-1", b"[]", b'"2"', b"2,3,4,5,6"):
            with self.subTest(item=item):
                self.assertIsNone(
                    solver.submitted_ids(
                        result, raw.replace(b",2]", b"," + item + b"]")
                    )
                )
        for data in (
            None,
            b"",
            b"invalid",
            b"[]",
            b'{"gate":null}',
            raw.replace(b'"target"', b'"target":1,"target"'),
        ):
            with self.subTest(data=data):
                self.assertIsNone(solver.submitted_ids(result, data))
