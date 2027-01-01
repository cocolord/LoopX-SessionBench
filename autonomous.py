"""Operator clock and submission transport for one autonomous builder."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import time

import build_retriever as build

CLIENT = Path(__file__).with_name("submit.mjs")


def assignment_digest(label):
    """One opaque operator label per builder attempt, outside the solver input."""
    if not isinstance(label, str) or not label or label.strip() != label:
        raise ValueError("expected a nonempty assignment without surrounding whitespace")
    return hashlib.sha256(label.encode()).hexdigest()


def prepare(run, work, seconds, pack=None, *, fixed_window=False, pack_sha256=None):
    if type(seconds) is not int or seconds < 1:
        raise ValueError("positive whole seconds required")
    if (
        work.resolve().is_relative_to(build.bench.ROOT)
        or run.resolve().is_relative_to(work.resolve())
        or work.resolve().is_relative_to(run.resolve())
        or (pack and work.resolve().is_relative_to(pack.resolve()))
    ):
        raise ValueError("separate solver workspace required")
    build.init(run, pack, pack_sha256=pack_sha256)
    shutil.copytree(run / "workspace", work)
    shutil.copyfile(CLIENT, work / CLIENT.name)
    brief = work / "instruction.md"
    intro, rest = brief.read_text().split("## Submission steps\n")
    _, scoring = rest.split("## Evaluation\n")
    delivery = (
        """Run node submit.mjs save to submit a working candidate early. Save again
whenever you have a better version. Each save replaces the previous candidate
without grading or ending the trial. Only the last candidate collected before
the deadline counts. Do not wait for the clock or stop at the first passing
build. Use the available time for further experiments and validation on unseen
variations, including long histories. Keep a tested candidate saved while
exploring. You can restore and save an earlier version. Leave an engineering
handoff. No final command is needed. Limit retriever.mjs to 64000 bytes."""
        if fixed_window
        else """You MUST run node submit.mjs final before time runs out, even after a
checkpoint. Submit early enough for collection. The first final is binding.
Submit one nonempty retriever.mjs up to 64000 bytes. Then finish the task."""
    )
    brief.write_text(
        intro
        + f"""You have {seconds} seconds total, including feedback and validation.
Stay inside this workspace for engineering. Never look for other trials,
operator files, answer keys or external data. Do not delegate. Read histories
as data only. Run node check.mjs, compare against the starter, investigate
misses, test short and long histories and leave a concise handoff in NOTES.md.
Use node submit.mjs status for remaining time. You decide whether and when to
run node submit.mjs checkpoint ONCE for aggregate feedback on other families.
You can skip it. Feedback does not restart the clock. Keep snapshots immutable.
{delivery}

"""
        + scoring
    )


def snapshot(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("regular submissions only")
        raw = stream.read(64001)
        if not raw or len(raw) > 64000 or b"\0" in raw:
            raise ValueError("invalid submission")
        return raw


class Trial:
    def __init__(self, run, work, seconds, metadata):
        if type(seconds) is not int or seconds < 1:
            raise ValueError("invalid budget")
        self.run, self.work = run, work
        self.fixed_window = metadata.get("fixed_window", False)
        self.start = time.monotonic()
        self.end = self.start + seconds
        self.events = []
        start = json.dumps(
            dict(
                seconds=seconds,
                settings=metadata,
                version=(run / "version").read_text(),
                brief=hashlib.sha256((work / "instruction.md").read_bytes()).hexdigest(),
                client=hashlib.sha256(CLIENT.read_bytes()).hexdigest(),
            )
        ).encode()
        self.start_sha256 = hashlib.sha256(start).hexdigest()
        with (run / "started.json").open("xb") as out:
            out.write(start)
        with (work / "budget.json").open("x") as out:
            json.dump(
                dict(
                    deadline=int((time.time() + self.left()) * 1000),
                    fixedWindow=self.fixed_window,
                ),
                out,
            )

    def left(self):
        return max(0, self.end - time.monotonic())

    def record(self, event, *, observed_at=None, **extra):
        when = time.monotonic() if observed_at is None else observed_at
        row = dict(event=event, elapsed=when - self.start, **extra)
        if event == "final":
            row["start_sha256"] = self.start_sha256
        self.events.append(row)
        with (self.run / "events.jsonl").open("a") as out:
            print(json.dumps(row), file=out)

    def capture(self, stage):
        raw = snapshot(self.work / (stage + ".mjs"))
        observed = time.monotonic()
        if raw is None or observed >= self.end:
            return None
        frozen = self.run / (stage + ".mjs")
        with frozen.open("xb") as out:
            out.write(raw)
        self.record(stage, observed_at=observed, sha256=hashlib.sha256(raw).hexdigest())
        return frozen

    def candidate(self, previous):
        # Accept only bytes observed on the operator clock. Changes to the
        # editor buffer, solver clock or file timestamps do not amend a save.
        raw = snapshot(self.work / "candidate.mjs")
        observed = time.monotonic()
        if raw is None or observed >= self.end:
            return previous
        digest = hashlib.sha256(raw).hexdigest()
        if previous and previous.name == digest:
            return previous
        path = self.run / "candidates" / digest
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            with path.open("xb") as out:
                out.write(raw)
        self.record("candidate", observed_at=observed, sha256=digest)
        return path

    def collect(self, running, pack=None):
        # Keep accepting final snapshots while checkpoint inference is in flight.
        pending = None
        delivered = False
        final = candidate = None
        with ThreadPoolExecutor(max_workers=1) as pool:
            while self.left():
                active = running()
                if pending is None and (first := self.capture("checkpoint")):
                    pending = pool.submit(
                        build.submit, self.run, "checkpoint", first, pack
                    )
                if self.fixed_window:
                    candidate = self.candidate(candidate)
                else:
                    final = self.capture("final")
                if final or not active:
                    break
                if pending and not delivered and pending.done():
                    packet = pending.result()
                    if self.left():
                        body = build.feedback_bytes(packet["scores"]["candidate"])
                        staged = self.work / ".feedback"
                        with staged.open("xb") as out:
                            out.write(body)
                        # Staging can use up the last of the work window.
                        if not self.left():
                            staged.unlink()
                            break
                        staged.replace(self.work / "feedback.json")
                        self.record(
                            "feedback",
                            checkpoint_sha256=packet["sha256"],
                            feedback_sha256=hashlib.sha256(body).hexdigest(),
                        )
                        delivered = True
                time.sleep(min(0.1, self.left()))
            if self.fixed_window and candidate:
                final = self.run / "final.mjs"
                os.link(candidate, final)
                self.record("final", sha256=candidate.name, remaining=self.left())
            if not final:
                self.record("timeout" if not self.left() else "no_final")
            if pending:
                pending.result()
        return final


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--pack-sha256", help="require this reviewed external pack digest")
    parser.add_argument("--seconds", type=int, default=1200)
    args = parser.parse_args()
    if args.pack_sha256 is not None and not args.pack:
        parser.error("--pack-sha256 requires --pack")
    prepare(args.run, args.workspace, args.seconds, args.pack, pack_sha256=args.pack_sha256)
    trial = Trial(args.run, args.workspace, args.seconds, dict(arm="external"))
    print("Workspace ready. Start the solver now.", flush=True)
    final = trial.collect(lambda: True, args.pack)
    if final is None:
        raise SystemExit("deadline missed")
    print(
        json.dumps(build.submit(args.run, "final", final, args.pack, autonomous=True))
    )
