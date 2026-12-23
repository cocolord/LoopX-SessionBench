"""Run an agent-chosen search over one synthetic history. No judgments or task metadata."""

import argparse
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def loopx_search(checkout, history, queries):
    script = Path(__file__).with_name("loopx_session.mjs").resolve()
    with TemporaryDirectory() as home:
        result = subprocess.run(
            [
                "node",
                "--experimental-transform-types",
                "--disable-warning=ExperimentalWarning",
                script,
                Path(checkout).resolve(strict=True),
            ],
            input=json.dumps(dict(history=history, queries=queries)),
            env=dict(PATH=os.environ["PATH"], HOME=home),
            cwd=home,
            timeout=120,
            capture_output=True,
            encoding="utf-8",
        )
    if result.returncode:
        raise ValueError(
            "LoopX provider failed. Check Node, checkout and projection fidelity."
        )
    batches = json.loads(result.stdout)
    if not isinstance(batches, list) or len(batches) != len(queries):
        raise ValueError("missing search results")
    for ids in batches:
        if (
            not isinstance(ids, list)
            or len(ids) > 5
            or not all(type(i) is int and 0 < i <= len(history) for i in ids)
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("invalid result mapping")
    return batches


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    provider = parser.add_mutually_exclusive_group(required=True)
    provider.add_argument("--loopx", type=Path)
    provider.add_argument("--obelisk", type=Path)
    parser.add_argument("history", type=Path)
    parser.add_argument("query", nargs="+")
    args = parser.parse_args()
    history = list(
        map(json.loads, args.history.read_text(encoding="utf8").splitlines())
    )
    if not history or any(r["seq"] != i for i, r in enumerate(history, 1)):
        parser.error("expected contiguous history")
    if args.loopx:
        batches = loopx_search(args.loopx, history, args.query)
    else:
        from obelisk_baseline import search

        batches = [search(args.obelisk, history, q) for q in args.query]
    for q, ids in zip(args.query, batches, strict=True):
        print(
            json.dumps(
                {"query": q, "hits": [history[i - 1] for i in ids]}, ensure_ascii=False
            )
        )
