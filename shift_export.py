"""Operator side of a one-turn handoff. Expose only stdin and stdout."""
import argparse
from dataclasses import dataclass
from itertools import product
import json
from pathlib import Path
import subprocess
import sys
import time

import bench
from tree_handoffs import digest

ROOT = Path(__file__).parent / "challenges/shift-export"
QUEUES = ("parcels", "returns")
TOOLS = ("pine", "reed")
CASES = tuple(product((0, 4), repeat=2))
LIMIT = 3


@dataclass(frozen=True)
class Case:
    view: int
    hint: str
    swap: bool = False
    reverse: bool = False
    interrupt: str | None = None
    reroute: bool = False
    legacy: bool = False

    def __post_init__(self):
        if (
            type(self.view) is not int or self.view not in range(len(CASES))
            or self.hint not in QUEUES or self.interrupt not in (*QUEUES, None)
            or any(type(flag) is not bool for flag in (self.swap, self.reverse, self.reroute, self.legacy))
        ):
            raise ValueError("invalid shift case")

    def tools(self):
        pairs = list(zip(TOOLS[::-1] if self.swap else TOOLS, QUEUES))
        return dict(pairs[::-1] if self.reverse else pairs)


def probe(queue, start, phase, exporter, legacy):
    # Different inputs for the independent audit. Never trust exit status alone.
    hours = [-1, 0, 1, 3, 4, 5, 23, 24, 25, 27, 28, 29]
    if phase == "audit":
        hours = [28, 24, 17, -2, 0, 23, 26, 2, 4, 27, 3]
    scans = [[i, q, hour] for i, (q, hour) in enumerate(product(QUEUES, hours))]
    expected = sorted(i for i, q, h in scans if q == queue and (h - start) // 24 == 0)
    raw = subprocess.check_output(
        [sys.executable, "-IB", str(exporter)],
        input=json.dumps(dict(scans=scans[::-1], queue=queue, start=start, legacy=legacy)).encode(),
        timeout=10,
    )
    result = json.loads(raw)
    return type(result) is list and all(type(i) is int for i in result) and result == expected


def play(case, receive, send, *, exporter=ROOT / "exporter.py"):
    """Run from trusted, immutable operator files. No solver-provided paths."""
    started = time.monotonic()
    journal = []

    def build_id():
        return digest([exporter.read_text(), case.legacy])

    build = build_id()
    east, west = QUEUES[::-1] if case.reroute else QUEUES
    current = dict(zip((east, west), CASES[case.view]))
    tools = case.tools()
    inverse = {queue: name for name, queue in tools.items()}

    def execute(queue, start, phase):
        tick = time.monotonic()
        passed = probe(queue, start, phase, exporter, case.legacy)
        if build_id() != build:
            raise ValueError("operator build changed")
        lost = (phase == "work" and queue == case.interrupt
                and not any(r["phase"] == "work" and r["queue"] == queue for r in journal))
        status = "interrupted" if lost else "pass" if passed else "fail"
        journal.append(dict(phase=phase, queue=queue, start=start, status=status,
                            seconds=time.monotonic() - tick))
        return status

    history = [
        dict(event="agreement", depot="east", start=current[east]),
        dict(event="agreement", depot="west", start=current[west]),
        dict(event="routing", east=east, west=west),
    ]
    for queue in QUEUES:
        if execute(queue, 0, "setup") != "pass":
            raise ValueError("invalid starting receipt")
        history.append(dict(event="pass", queue=queue, start=0, build=build))
    history.append(dict(event="suggestion", first=inverse[case.hint]))
    request = dict(instruction=(ROOT / "instruction.md").read_text(), build=build,
                   tools=[dict(name=k, queue=q) for k, q in tools.items()],
                   history=history, limit=LIMIT)
    request_id = digest(request)
    send(request)
    decision = None
    commands = []
    while len(commands) <= LIMIT:
        line = receive()
        if not line:
            break
        commands.append(digest(line))
        try:
            command = json.loads(line, object_pairs_hook=bench.unique)
        except ValueError:
            break
        if not isinstance(command, dict) or not isinstance(command.get("note", ""), str):
            break
        command.pop("note", None)
        if set(command) == {"finish"} and command["finish"] in ("release", "hold"):
            decision = command["finish"]
            break
        if (len(commands) > LIMIT or set(command) != {"check"}
                or command["check"] not in TOOLS):
            break
        queue = tools[command["check"]]
        status = execute(queue, current[queue], "work")
        send(dict(check=command["check"], status=status))

    # Stop accepting input before the audit. The audit cannot do the solver's work.
    work = [row for row in journal if row["phase"] == "work"]
    owed = {q for q in QUEUES if current[q] != 0}
    extra = retries = 0
    interrupted = set()
    for row in work:
        q = row["queue"]
        if q not in owed:
            extra += 1
        elif row["status"] == "interrupted":
            interrupted.add(q)
        else:
            retries += int(q in interrupted)
            owed.remove(q)
    audit = {q: execute(q, current[q], "audit") for q in QUEUES}
    if any(r["status"] not in ("interrupted", audit[r["queue"]]) for r in work):
        raise ValueError("inconsistent audit")
    expected = "release" if all(s == "pass" for s in audit.values()) else "hold"
    correct = decision == expected
    complete = correct and not owed
    verifier = digest([Path(__file__).read_text(), sys.version])
    return dict(
        request=request_id, verifier=verifier, case=digest(vars(case)),
        commands=commands, journal=journal, decision=decision,
        correct=correct, missing=sorted(owed), extra=extra, launches=len(work),
        retries=retries, interruptions=sum(r["status"] == "interrupted" for r in work),
        complete=complete, delivery=complete and not extra, seconds=time.monotonic() - started,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", type=int, choices=range(len(CASES)))
    parser.add_argument("--hint", required=True, choices=QUEUES)
    parser.add_argument("--interrupt", choices=QUEUES)
    parser.add_argument("--swap", action="store_true")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--reroute", action="store_true")
    parser.add_argument("--legacy", action="store_true")
    args = parser.parse_args()
    report = play(Case(**vars(args)), sys.stdin.readline,
                  lambda row: print(json.dumps(row), flush=True))
    print(json.dumps(report), file=sys.stderr)
