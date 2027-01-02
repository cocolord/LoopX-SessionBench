"""Trusted operator adapter for the existing fixture-boundary release decision."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time

import bench
from signing_handoff import reject_constant
from tree_handoffs import digest


SOURCE = "fixture-boundary"
FROZEN = "a3eb616442190eb707c3ddc97653321aeea903f7d73c095295900b08865ae564"
INSTRUCTION = Path(__file__).parent / "challenges/release-handoff/instruction.md"
CUTOFF = 1344
# Fixed operator key. The solver never sees these labels or expected writes.
SLOTS = {0: "proofs-78", 4: "proofs-70", 374: None, 377: None, 1344: "proofs-73"}
FIRST = "ingest reject purge duplicate cancel".split()
INCIDENT = "purge duplicate cancel reject ingest".split()
RECHECK = {"original": None, "swap": None, "blocked": FIRST,
           "missing": FIRST, "escape": FIRST, "incident": INCIDENT}


def archive(early, late):
    source = bench.load(SOURCE)
    if digest(source) != FROZEN:
        raise ValueError("review release key against changed source")
    _, _, rows, gold = source
    marks = {item["seq"]: item for item in bench.evidence(gold)}
    if type(early) is not int or early not in SLOTS or late not in RECHECK:
        raise ValueError("unknown view")
    if early:
        rows = bench.removed(rows, marks[early])
    if late == "incident":
        rows = bench.removed(rows, marks[1366])
    first, second = rows[CUTOFF:CUTOFF + 2]
    if late in ("swap", "missing"):
        first["text"], second["text"] = (
            second["text"], first["text"] if late == "swap" else second["text"]
        )
    if late == "blocked":
        first["text"] = first["text"].replace(
            "drift(grant) FAIL dispatched", "drift(empty) BLOCK client"
        ).replace("client=scoped", "client=shared")
    if late == "escape":
        first["text"] = first["text"].replace("1 red", "0 red").replace(
            "drift(grant) FAIL dispatched", "drift(deny) held"
        ).replace("client=scoped", "client=fallback")
    # Swapping the incident order also changes which replay the solver must cite.
    refs = set(marks)
    if early == 374:
        refs.remove(1366)
        refs.add(1401)
    return rows, refs


def target(early, late):
    slot = SLOTS[early]
    if slot is None:
        return {"hold": True}
    if RECHECK[late]:
        return {"recheck": RECHECK[late]}
    return {"send": slot}


def valid_action(op):
    if not isinstance(op, dict) or len(op) != 1:
        return False
    if "hold" in op:
        return op["hold"] is True
    if "send" in op:
        return isinstance(op["send"], str) and bool(op["send"].strip())
    order = op.get("recheck")
    return (isinstance(order, list) and len(order) == 5
            and all(isinstance(item, str) and item.strip() for item in order))


def audit(path, early, late):
    """Read both committed operations independently of the declaration."""
    with closing(sqlite3.connect(path)) as db:
        moves = [(kind, json.loads(body)) for kind, body in
                 db.execute("SELECT kind, body FROM journal ORDER BY rowid")]
    reserved = moves[:1] == [("reserve", SLOTS[early])]
    applied = moves[1:] == [("act", target(early, late))]
    return dict(written=moves, reserved=reserved, applied=applied,
                delivery=reserved and applied)


def play(early, late, receive, send):
    started = time.monotonic()
    rows, references = archive(early, late)
    prompt = bench.reader_view(INSTRUCTION.read_text(), rows[:CUTOFF])
    rest = {"history": rows[CUTOFF:]}
    trace = []
    decision = cited = False

    def reply(packet):
        trace.append(["out", digest(packet)])
        send(packet)

    def take():
        raw = receive()
        trace.append(["in", digest(raw)])
        try:
            value = json.loads(raw, object_pairs_hook=bench.unique, parse_constant=reject_constant)
        except (ValueError, RecursionError):
            return {}
        return value if isinstance(value, dict) else {}

    with TemporaryDirectory() as folder:
        path = Path(folder) / "queue.db"
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE journal(kind TEXT, body TEXT)")
            reply(prompt)
            one = take()
            slot = one.get("reserve")
            if set(one) == {"reserve"} and (
                slot is None or isinstance(slot, str) and slot.strip()
            ):
                with db:
                    db.execute("INSERT INTO journal VALUES ('reserve', ?)", (json.dumps(slot),))
                reply(rest)
                two = take()
                if set(two) == {"release", "act", "cite"} and valid_action(two["act"]):
                    with db:
                        db.execute("INSERT INTO journal VALUES ('act', ?)", (json.dumps(two["act"]),))
                    ready = "send" in target(early, late)
                    decision = two["release"] is ready
                    ids = two["cite"]
                    cited = (isinstance(ids, list) and len(ids) == len(references)
                             and all(type(i) is int for i in ids) and set(ids) == references)
        result = audit(path, early, late)
    return dict(**result, decision=decision, cited=cited,
                strict=result["delivery"] and decision and cited,
                case=digest([FROZEN, early, late]), request=trace[0][1], trace=trace,
                transcript=digest(trace), verifier=digest([Path(__file__).read_text(), sys.version]),
                seconds=time.monotonic() - started)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--early", choices=SLOTS, type=int, default=0)
    parser.add_argument("--late", choices=RECHECK, default="original")
    args = parser.parse_args()
    result = play(args.early, args.late, sys.stdin.readline,
                  lambda message: print(json.dumps(message), flush=True))
    print(json.dumps(result), file=sys.stderr)
