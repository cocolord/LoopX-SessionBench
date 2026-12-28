"""BM25 control inside the isolated recall worker. Arguments arrive as data."""

import argparse
import json
import sys

import bench


def main():
    data = json.load(sys.stdin)
    parser = argparse.ArgumentParser(
        prog="recall",
        description="Rank events by BM25. Page through matching records within 32 KiB per call.",
    )
    parser.add_argument("query")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=10)
    parser.add_argument(
        "--start", type=int, default=0, help="Character offset inside each event"
    )
    parser.add_argument("--chars", type=int, default=500)
    args = parser.parse_args(data["argv"])
    if (
        min(args.start, args.offset) < 0
        or not 1 <= args.limit <= 100
        or not 1 <= args.chars <= 16000
    ):
        parser.error("use nonnegative offsets, 1–100 hits and 1–16000 characters")
    history = data["history"]
    ids = bench.bm25(history, args.query, limit=None)
    # Review packets may omit an event while retaining the original IDs.
    by_id = {row["seq"]: row["text"] for row in history}
    for seq in ids[args.offset : args.offset + args.limit]:
        text = by_id[seq]
        print(
            json.dumps(
                dict(
                    seq=seq,
                    length=len(text),
                    text=text[args.start : args.start + args.chars],
                ),
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
