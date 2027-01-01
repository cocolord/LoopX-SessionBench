"""Exercise a reviewed stateless recall module on synthetic handoffs, outside scoring."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import secrets
from tempfile import TemporaryDirectory
import time

import autonomous
import bench
import native

CLIENT = "python:3.11-bookworm@sha256:726d304906fa5eb468e5531e366548d1903286352f5adb54ef508ac01fbd80c6"


def fixtures():
    old, current, replacement = (secrets.token_hex(12) for _ in range(3))
    stale = dict(seq=1, session="s01", kind="note", text="Withdrawn receipt " + old)
    for size, token in [(120, current), (1200, current), (1200, replacement)]:
        prefix = "Release notebook. "
        body = (prefix + "Review step logged. " * 60)[: size - len(token) - 1]
        yield [
            stale,
            dict(seq=2, session="s02", kind="handoff", text=body + " " + token),
        ]


def observe(history, help_texts, outputs, queries):
    def first_match(row, replies):
        marker = row["text"][-24:]
        pattern = re.compile(rf"\b{marker}\b")
        return next((i for i, text in enumerate(replies, 1) if pattern.search(text)), None)

    stable = bool(help_texts[0].strip()) and help_texts[0] == help_texts[1]
    target = first_match(history[1], outputs)

    return dict(
        help_nonempty=all(text.strip() for text in help_texts),
        help_stable=stable,
        calls_matching_help=outputs.count(help_texts[0]) if stable else None,
        help_contains_marker=any(first_match(row, help_texts) for row in history),
        help_query_matches=sum(
            any(q.casefold() in text.casefold() for text in help_texts) for q in queries
        ),
        first_target_call=target,
        target_visible=target is not None,
        decoy_visible=first_match(history[0], outputs) is not None,
    )


def exercise(task, module, history, calls, queries):
    (task / "environment/history.jsonl").write_text(
        "".join(json.dumps(r) + "\n" for r in history)
    )
    name = "sb-probe-" + secrets.token_hex(10)
    start = time.monotonic()
    native.docker(
        "run",
        "-d",
        "--pull=never",
        "--network=none",
        "--name",
        name,
        "--memory=256m",
        "--cpus=1",
        "--pids-limit=64",
        "--security-opt=no-new-privileges",
        CLIENT,
        "sleep",
        "300",
    )
    try:
        digest = native.attach_candidate(name, task, module, view=native.view_digest(task))
        worker = name + "-tool"

        def invoke(args):
            try:
                raw = native.docker("exec", "-u", "1000:1000", name, "recall", *args)
            except RuntimeError:
                # A worker failure is still an attempt.
                return None
            return raw.decode("utf-8")

        replies = [invoke(["--help"]) for _ in range(2)]
        before = native.setup_records(worker, "candidate")
        replies.extend(invoke(args) for args in calls)
        logs = [json.loads(row) for row in before]
        logs.extend(native.solver_records(worker, before))
        if len(logs) != len(replies) or any(
            row["ok"] != (reply is not None)
            or (reply is not None and len(reply.encode()) != row["size"])
            for row, reply in zip(logs, replies)
        ):
            raise ValueError("incomplete worker receipts")
    finally:
        try:
            native.docker("rm", "-f", name + "-tool")
        finally:
            native.docker("rm", "-f", name)
    texts = [r or "" for r in replies]
    observation = observe(history, texts[:2], texts[2:], queries)
    first = observation["first_target_call"]
    return dict(
        **observation,
        worker_bytes_through_target=(
            sum(row["size"] for row in logs[: 2 + first]) if first is not None else None
        ),
        calls=len(logs),
        failed_calls=replies.count(None),
        worker_ms=sum(r["ms"] for r in logs),
        output_bytes=sum(r["size"] for r in logs),
        elapsed_seconds=round(time.monotonic() - start, 3),
        module_sha256=digest,
    )


def probe(source, calls):
    if (
        not isinstance(calls, list)
        or not calls
        or any(
            not isinstance(args, list)
            or not args
            or "--help" in args
            or not all(isinstance(s, str) and "\0" not in s for s in args)
            for args in calls
        )
    ):
        raise ValueError("expected nonempty recall argument arrays excluding --help")
    raw = autonomous.snapshot(source)
    if not raw:
        raise ValueError("missing submission")
    queries = {
        bench.metadata(p.read_text())["query"] for p in bench.TASKS.glob("*/task.json")
    }
    views = []
    with TemporaryDirectory() as tmp:
        task = Path(tmp)
        (task / "environment").mkdir()
        module = task / "submission.mjs"
        module.write_bytes(raw)
        for label, history in zip(
            ("short", "long", "changed"), fixtures(), strict=True
        ):
            row = exercise(task, module, history, calls, queries)
            if row["module_sha256"] != hashlib.sha256(raw).hexdigest():
                raise ValueError("submission changed")
            views.append(dict(view=label, **row))
    return dict(
        calls_sha256=hashlib.sha256(json.dumps(calls).encode()).hexdigest(),
        public_queries=len(queries),
        views=views,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", type=Path)
    parser.add_argument(
        "--calls",
        required=True,
        type=json.loads,
        help="JSON list of argv arrays after recall",
    )
    args = parser.parse_args()
    print(json.dumps(probe(args.module, args.calls), indent=2))
