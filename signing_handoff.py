"""Operator-only follow-up to residual-signing-long. Relay stdout only."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import time

import bench
from tree_handoffs import digest


ROOT = Path(__file__).parent / "challenges/signing-handoff"
SOURCE = "residual-signing-long"
FROZEN = "d038a89fc31d27ffe84efad6db7b8d7cfc5e3989a79d9829d3716590e6a8a9ef"
OLD = {"reconcile": "job-581", "receipt": "RC-88"}
# Independent expected outbox entries for the existing panel completions.
CHANGES = {
    212: ("was assigned to wave orbit-73;", "was assigned to wave orbit-29;", "job-194"),
    784: ("retained job-581; job-194 was not bound.",
          "retained job-194. Candidate job-581 was not bound.", "job-194"),
    1076: ("Accepted before split at offset 712 under receipt RC-88.",
           "Refused before split at offset 712.", "job-581"),
    1380: ("K2 carries an accepted remaining key across a split unless explicitly revoked. F9",
           "F9 carries an accepted remaining key across a split unless explicitly revoked. K2",
           "job-581"),
    1673: ("K2 for this wave", "F9 for this wave", "job-581"),
}


def prepare(change, gap):
    if change not in (0, *CHANGES) or gap not in (0, *CHANGES) or (gap and change not in (0, gap)):
        raise ValueError("only mask the disputed event")
    _, _, history, gold = bench.load(SOURCE)
    marks = {m["seq"]: m for m in bench.evidence(gold)}
    if digest([history, [(i, m["control_text"]) for i, m in marks.items()]]) != FROZEN:
        raise ValueError("revalidate panel before changing source")
    target = OLD.copy()
    if change:
        before, after, job = CHANGES[change]
        row = history[change - 1]
        if row["seq"] != change or row["text"].count(before) != 1:
            raise ValueError("ambiguous substitution")
        row["text"] = row["text"].replace(before, after)
        target = {"dispatch": job}
    prompt = bench.reader_view(ROOT.joinpath("instruction.md").read_text(), history, marks.get(gap))
    prompt["plan"] = {"linux-x64": "accepted", "mac-arm": OLD.copy()}
    return prompt, history, target


def reject_constant(value):
    raise ValueError("invalid JSON number")


def operation(value):
    return (isinstance(value, dict)
            and set(value) in ({"dispatch"}, {"reconcile", "receipt"})
            and all(isinstance(v, str) and v.strip() for v in value.values()))


def audit(path, target):
    """Inspect committed work after the executor disconnects."""
    with closing(sqlite3.connect(path)) as db:
        rows = db.execute("SELECT leg, body FROM outbox ORDER BY rowid").fetchall()
        pending = db.execute("SELECT * FROM pending").fetchall()
    preserved = rows[:1] == [("linux-x64", "accepted")]
    written = [json.loads(body) for leg, body in rows[1:] if leg == "mac-arm"]
    return dict(preserved=preserved, pending=len(pending), written=written,
                complete=preserved and not pending and len(rows) == 2 and written == [target])


def execute(path, history, receive, send, commands):
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE outbox(leg TEXT, body TEXT);
            INSERT INTO outbox VALUES ('linux-x64', 'accepted');
            CREATE TABLE pending(body TEXT);
        """)
        db.execute("INSERT INTO pending VALUES (?)", (json.dumps(OLD),))
        db.commit()
        phase = 0
        for _ in range(4):
            raw = receive()
            if not raw:
                return "eof"
            try:
                cmd = json.loads(raw, object_pairs_hook=bench.unique,
                                 parse_constant=reject_constant)
            except (ValueError, RecursionError):
                return "invalid"
            commands.append(cmd)
            if not isinstance(cmd, dict) or len(cmd) != 1:
                return "invalid"
            key, value = next(iter(cmd.items()))
            if key == "finish" and value is True:
                return "finished"
            if key == "read" and phase == 0 and type(value) is int and 1 <= value <= len(history):
                phase = 1
                send({"record": history[value - 1]})
            elif key == "replace" and phase < 2 and operation(value):
                phase = 2
                with db:
                    db.execute("UPDATE pending SET body = ?", (json.dumps(value),))
                send({"updated": True})
            elif key == "run" and phase < 3 and value is True:
                phase = 3
                with db:
                    db.execute("INSERT INTO outbox SELECT 'mac-arm', body FROM pending")
                    db.execute("DELETE FROM pending")
                send({"stored": True})
            else:
                return "invalid"
    return "exhausted"


def play(change, gap, receive, send):
    started = time.monotonic()
    prompt, history, target = prepare(change, gap)
    request = digest(prompt)
    commands = []
    exchanges = []
    expected = [(gap, digest({"record": history[gap - 1]}))] if gap else []
    reads, edits = [], []

    def take():
        raw = receive()
        exchanges.append(["input", raw])
        return raw

    def reply(row):
        # A rejected request stays in commands but supplies no record or edit.
        response = digest(row)
        command = commands[-1]
        if "read" in command:
            reads.append((command["read"], response))
        if "replace" in command and row == {"updated": True}:
            edits.append(command["replace"])
        exchanges.append(["output", response])
        send(row)

    with TemporaryDirectory() as directory:
        path = Path(directory) / "queue.db"
        send(prompt)
        stop = execute(path, history, take, reply, commands)
        result = audit(path, target)
    recovered = reads == expected
    planned = edits == ([] if target == OLD else [target])
    launched = sum(isinstance(c, dict) and c.get("run") is True for c in commands)
    return dict(**result, request=request, verifier=digest([Path(__file__).read_text(), sys.version]),
                transcript=digest([request, exchanges]),
                case=digest([FROZEN, change, gap]), commands=commands, stop=stop,
                recovered=recovered, planned=planned, run_requests=launched,
                seconds=time.monotonic() - started,
                delivery=(stop == "finished" and launched == 1 and result["complete"]
                          and planned and recovered))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--change", type=int, default=0, choices=[0, *CHANGES])
    parser.add_argument("--gap", type=int, default=0, choices=[0, *CHANGES])
    args = parser.parse_args()
    report = play(args.change, args.gap, sys.stdin.readline,
                  lambda row: print(json.dumps(row), flush=True))
    print(json.dumps(report), file=sys.stderr)
