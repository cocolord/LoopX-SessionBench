"""Operator for the multi-stage Build a session retriever challenge."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess

import bench
import private_pack

ROOT = Path(__file__).resolve().parent / "challenges/build-retriever"
IMAGE = "node:24.21.0-bookworm@sha256:3d27e5c11e5786e309ec3e03f93ae536eb36e6e5eb3714d5eb3300a36157add0"


def groups():
    plan = json.loads(
        (ROOT / "groups.json").read_text(), object_pairs_hook=bench.unique
    )
    owner = {}
    for stage in ("develop", "checkpoint", "final"):
        for family in plan[stage]:
            if family in owner:
                raise ValueError("repeated family")
            owner[family] = stage
    rows = []
    for folder in sorted(bench.TASKS.iterdir()):
        if not folder.is_dir():
            continue
        meta = json.loads((folder / "task.json").read_text())
        rows.append(
            dict(
                task=folder.name,
                family=meta["family"],
                stage=owner.get(meta["family"], "unassigned"),
                panel=bench.panel(meta),
                dimensions=[d["id"] for d in meta["dimensions"]],
            )
        )
    if set(owner) - {r["family"] for r in rows}:
        raise ValueError("missing family")
    return rows


def _release(pack):
    if isinstance(pack, private_pack.Release):
        return pack
    return private_pack.inspect_pack(pack)


def cases(stage, pack=None):
    if pack and stage == "develop":
        raise ValueError("public development only")
    if pack is not None:
        pack = _release(pack)
    load = pack.load if pack else bench.load
    for r in pack.rows if pack else groups():
        if r["stage"] == stage:
            instruction, t, h, gold = load(r["task"])
            details = dict(r, report_group=bench.report_group(t, h, gold))
            data = dict(query=t["query"], instruction=instruction, history=h)
            yield details, data, gold


def prepare(dest):
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    for name in ("instruction.md", "retriever.mjs", "check.mjs"):
        shutil.copyfile(ROOT / name, dest / name)
    examples = [
        dict(input=data, required=[m["seq"] for m in bench.evidence(gold)])
        for _, data, gold in cases("develop")
    ]
    (dest / "develop.json").write_text(json.dumps(examples, ensure_ascii=False))


def run_module(source, data):
    # Pass the module and one unlabeled input only. No host mounts, checkout,
    # other histories, runtime credentials or solution files in the container.
    if not source or len(source.encode()) > 64000 or "\0" in source:
        return None
    proc = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-i",
            "--pull=never",
            "--network=none",
            "--read-only",
            # Match check.mjs and preserve Node file entrypoint semantics.
            "--tmpfs=/work:rw,nosuid,nodev,noexec,size=128k,mode=1777",
            "--workdir=/work",
            "--cpus=1",
            "--memory=512m",
            "--pids-limit=48",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--user=1000:1000",
            IMAGE,
            "bash",
            "-o",
            "pipefail",
            "-c",
            'printf "%s" "$1" > retriever.mjs && '
            "timeout -k 1 5 node retriever.mjs 2>/dev/null | head -c 4097",
            "evaluate",
            source,
        ],
        input=json.dumps(data).encode(),
        capture_output=True,
        timeout=30,
    )
    if proc.returncode == 125 or proc.stderr:
        raise RuntimeError("check Docker and pinned image availability")
    if proc.returncode or len(proc.stdout) > 4096:
        return None
    try:
        return json.loads(proc.stdout)
    except (UnicodeError, ValueError, RecursionError):
        return None


def score(r, data, gold, ids):
    try:
        found = len(bench.found(data["history"], ids, gold))
    except ValueError:
        return dict(**r, valid=False, complete=False, recall=0)
    need = len(bench.evidence(gold))
    return dict(**r, valid=True, complete=found == need, recall=found / need)


def summary(rows):
    by_family = {}
    for r in rows:
        by_family.setdefault(r["family"], []).append(r)
    return dict(
        tasks=len(rows),
        valid=sum(r["valid"] for r in rows),
        complete=sum(r["complete"] for r in rows),
        families=len(by_family),
        complete_families=sum(
            all(r["complete"] for r in rs) for rs in by_family.values()
        ),
        family_recall=sum(
            sum(r["recall"] for r in rs) / len(rs) for rs in by_family.values()
        )
        / len(by_family),
    )


def evaluate(stage, source, first=None, pack=None):
    results = {"candidate": [], "recent": [], "literal": [], "bm25": []}
    if first is not None:
        results["first_build"] = []
    for row, data, gold in cases(stage, pack):
        if first is not None:
            results["first_build"].append(
                score(row, data, gold, run_module(first, data))
            )
        h, q = data["history"], data["query"]
        for key, ids in {
            "candidate": run_module(source, data),
            "recent": [r["seq"] for r in h[-5:][::-1]],
            "literal": bench.baseline(h, {"query": q})[:5],
            "bm25": bench.bm25(h, q + " " + data["instruction"]),
        }.items():
            results[key].append(score(row, data, gold, ids))
    return {k: summary(rs) for k, rs in results.items()}, results


def fingerprint(pack=None, *, pack_sha256=None):
    if pack_sha256 is not None and pack is None:
        raise ValueError("external pack required for digest check")
    digest = hashlib.sha256()
    for p in [
        Path(__file__),
        Path(bench.__file__),
        Path(private_pack.__file__),
        *sorted(ROOT.iterdir()),
        *sorted(bench.TASKS.glob("*/*")),
    ]:
        if p.is_file():
            digest.update(p.relative_to(bench.ROOT).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(p.read_bytes()).digest())
    if pack is not None:
        verified = _release(pack).digest
        if pack_sha256 is not None and verified != pack_sha256:
            raise ValueError("pack digest mismatch, check the reviewed release")
        digest.update(verified.encode())
    return digest.hexdigest()


def init(run, pack=None, *, pack_sha256=None):
    if pack and (
        run.resolve().is_relative_to(bench.ROOT)
        or run.resolve().is_relative_to(pack.resolve())
    ):
        raise ValueError("external run directory required")
    version = fingerprint(pack, pack_sha256=pack_sha256)
    run.mkdir(mode=0o700, parents=True, exist_ok=False)
    prepare(run / "workspace")
    (run / "version").write_text(version)


def has_capture_journal(run, *, required=False):
    """Manual runs have neither file. A partial journal cannot prove a manual run."""
    start, events = run / "started.json", run / "events.jsonl"
    if not required and not start.exists() and not events.exists():
        return False
    if not start.is_file() or not events.is_file():
        raise ValueError("incomplete operator journal")
    return True


def feedback_bytes(aggregate):
    return json.dumps(aggregate).encode("utf-8")


def check_captures(run, digest, *, legacy=False, require_start=False):
    """Replay the capture sequence, including any publication between reads."""
    start = (run / "started.json").read_bytes()
    meta = json.loads(start, object_pairs_hook=bench.unique)
    start_digest = None
    seconds = meta["seconds"]
    fixed = meta["settings"].get("fixed_window", False)
    if type(seconds) is not int or seconds < 1 or type(fixed) is not bool:
        raise ValueError("invalid work window")

    previous = 0
    checkpoint = last_save = None
    feedback = None
    published = sealed = False
    for line in (run / "events.jsonl").read_text().splitlines():
        row = json.loads(line, object_pairs_hook=bench.unique)
        kind = row["event"]
        if kind in ("timeout", "no_final"):
            raise ValueError("trial ended without a final")
        if kind not in ("checkpoint", "candidate", "final", "feedback"):
            continue
        elapsed = row.get("elapsed")
        if (
            sealed
            or type(elapsed) not in (int, float)
            or not previous <= elapsed < math.inf
        ):
            raise ValueError("invalid capture timeline")
        previous = elapsed
        if kind == "feedback":
            # The rename can complete after the deadline. It cannot precede
            # the checkpoint, follow the seal, or publish twice.
            if checkpoint is None or published:
                raise ValueError("unexpected checkpoint feedback")
            published = True
            if legacy and "checkpoint_sha256" not in row and "feedback_sha256" not in row:
                continue  # Historical publication with unknown contents.
            feedback = row.get("feedback_sha256")
            if row.get("checkpoint_sha256") != checkpoint or not isinstance(feedback, str):
                raise ValueError("unbound feedback")
            continue
        # Only the operator seal may finish late, never the read of a module.
        if elapsed >= seconds and not (fixed and kind == "final"):
            raise ValueError("late capture")
        if kind == "checkpoint":
            if checkpoint is not None or not isinstance(row.get("sha256"), str):
                raise ValueError("invalid checkpoint capture")
            checkpoint = row["sha256"]
        elif kind == "candidate":
            if not fixed:
                raise ValueError("candidate save outside fixed window")
            last_save = row["sha256"]
        else:
            if row["sha256"] != digest or (fixed and last_save != digest):
                raise ValueError("unbound final")
            if require_start or "start_sha256" in row:
                start_digest = hashlib.sha256(start).hexdigest()
                if row.get("start_sha256") != start_digest:
                    raise ValueError("changed or missing trial start binding")
            sealed = True
    if not sealed:
        raise ValueError("missing final capture")
    capture = dict(checkpoint_sha256=checkpoint, feedback_sha256=feedback)
    if start_digest is not None:
        capture["start_sha256"] = start_digest
    if "assignment_sha256" in meta["settings"]:
        assignment = meta["settings"]["assignment_sha256"]
        if start_digest is None or not isinstance(assignment, str) or not assignment:
            raise ValueError("assignment requires a bound builder start")
        capture["assignment_sha256"] = assignment
    return capture


def checkpoint_source(run, digest, *, required=False, legacy=False, require_start=False):
    """Bind the replayed module and published aggregate to one trial."""
    journal = has_capture_journal(run, required=required)
    if not journal and legacy:
        return None, None  # Manual reuse has no operator evidence.
    previous = run / "checkpoint"
    receipt = None
    first = None
    if (previous / "results.json").is_file():
        receipt = json.loads(
            (previous / "results.json").read_bytes(), object_pairs_hook=bench.unique
        )
        module = previous / "submission.mjs"
        if not module.is_file():
            raise ValueError("missing checkpoint module")
        raw = module.read_bytes()
        if (
            receipt.get("stage") != "checkpoint"
            or hashlib.sha256(raw).hexdigest() != receipt.get("sha256")
        ):
            raise ValueError("checkpoint artifact changed")
        first = raw.decode(errors="replace")

    if not journal:
        return first, None
    capture = check_captures(run, digest, legacy=legacy, require_start=require_start)
    checkpoint, feedback = capture["checkpoint_sha256"], capture["feedback_sha256"]
    if checkpoint != (receipt["sha256"] if receipt is not None else None):
        raise ValueError("unbound checkpoint")
    if feedback is not None:
        try:
            aggregate = receipt["scores"]["candidate"]
        except (KeyError, TypeError) as exc:
            raise ValueError("missing checkpoint feedback") from exc
        if hashlib.sha256(feedback_bytes(aggregate)).hexdigest() != feedback:
            raise ValueError("changed checkpoint feedback")
    return first, capture


def submit(run, stage, module, pack=None, *, autonomous=False):
    # Use the same manifest for admission and every later read in this stage.
    if pack is not None:
        pack = private_pack.inspect_pack(pack)
    if (run / "version").read_text() != fingerprint(pack):
        raise ValueError("changed benchmark, use a new run")
    has_checkpoint = (run / "checkpoint" / "results.json").is_file()
    if stage == "final" and not has_checkpoint and not autonomous:
        raise ValueError("checkpoint required before final")
    if (
        stage not in ("checkpoint", "final")
        or module.is_symlink()
        or not module.is_file()
    ):
        raise ValueError("expected one regular module for this stage")
    data = module.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    first = capture = None
    if stage == "final":
        first, capture = checkpoint_source(
            run, digest, required=autonomous, require_start=True
        )
    folder = run / stage
    folder.mkdir(exist_ok=True)
    frozen = folder / "submission.mjs"
    if frozen.exists():
        if frozen.read_bytes() != data or (folder / "results.json").exists():
            raise ValueError("stage already sealed")
    else:
        with frozen.open("xb") as f:
            f.write(data)
    totals, details = evaluate(stage, data.decode(errors="replace"), first, pack)
    packet = dict(stage=stage, sha256=digest, scores=totals)
    with (folder / "results.json").open("x") as f:
        receipt = dict(**packet, details=details)
        if capture is not None:
            receipt["operator_capture"] = capture
        json.dump(receipt, f)
    return packet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["groups", "init", "checkpoint", "final"])
    parser.add_argument("run", nargs="?", type=Path)
    parser.add_argument("module", nargs="?", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument(
        "--with-digest", action="store_true", help="include the external pack SHA-256 with groups"
    )
    parser.add_argument("--pack-sha256", help="require this reviewed pack digest at init")
    opts = parser.parse_args()
    if opts.with_digest and (opts.action != "groups" or not opts.pack):
        parser.error("--with-digest requires groups and --pack")
    if opts.pack_sha256 is not None and (opts.action != "init" or not opts.pack):
        parser.error("--pack-sha256 requires init and --pack")
    if opts.action == "groups":
        if opts.pack:
            rows, digest = private_pack.verify(opts.pack)
            result = dict(pack_sha256=digest, groups=rows) if opts.with_digest else rows
        else:
            result = groups()
        print(json.dumps(result, indent=2))
    elif not opts.run:
        parser.error("run directory required")
    elif opts.action == "init":
        init(opts.run, opts.pack, pack_sha256=opts.pack_sha256)
    elif not opts.module:
        parser.error("submitted module required")
    else:
        print(json.dumps(submit(opts.run, opts.action, opts.module, opts.pack)))
