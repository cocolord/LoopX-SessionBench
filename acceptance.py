"""Score a frozen product on the public executable panel, outside the solver."""

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import mean
import subprocess

import autonomous
import bench
import build_retriever
import executable
import native


def load(path):
    return decode(path.read_bytes())


def decode(raw):
    return json.loads(raw, object_pairs_hook=bench.unique)


def frozen(run, *, expect_assignment=None):
    """Require the version accepted by the operator, not a mutable work file."""
    digest = hashlib.sha256(
        autonomous.snapshot(run / "final/submission.mjs")
    ).hexdigest()
    receipt = load(run / "final/results.json")
    if receipt["stage"] != "final" or receipt["sha256"] != digest:
        raise ValueError("changed final")
    bound = "operator_capture" in receipt
    _, capture = build_retriever.checkpoint_source(
        run, digest, required=bound, legacy=not bound
    )
    if not bound and capture and "start_sha256" in capture:
        raise ValueError("missing operator capture for bound trial")
    if bound and receipt["operator_capture"] != capture:
        raise ValueError("changed checkpoint history")
    assigned = capture.get("assignment_sha256") if capture else None
    if expect_assignment is not None:
        if assigned != autonomous.assignment_digest(expect_assignment):
            raise ValueError("mismatched builder assignment")
    elif assigned is not None:
        raise ValueError("missing expected builder assignment")
    if capture is not None:
        if hashlib.sha256(
            autonomous.snapshot(run / "final.mjs")
        ).hexdigest() != digest:
            raise ValueError("unbound final")
    return digest


def panel(exports):
    """Bind each public pair to the two histories and keys pinned by executable.py."""
    for family, case in executable.CASES.items():
        expected = {
            target: (executable.history_bytes(rows), ids)
            for target, rows, ids in executable.views(case)
        }
        tasks = sorted((exports / family).glob("*/instruction.md"))
        if len(tasks) != 2 or tasks[0].read_bytes() != tasks[1].read_bytes():
            raise ValueError("expected two identical handoffs")
        for instruction in tasks:
            task = instruction.parent
            key = load(task / "tests/key.json")
            if (
                key.get("policy") != family
                or instruction.read_text() != case.instruction()
                or any(key.get(k) != v for k, v in case.regression().items())
            ):
                raise ValueError("stale execution policy, regenerate both exports")
            env = task / "environment"
            executable.check_environment(env)
            paths = env / "paths.json"
            if (
                load(paths) != list(case.editable)
                or key.get("paths") != list(case.editable)
            ):
                raise ValueError("stale editable paths, regenerate both exports")
            executable.check_archive(env / "source.tar", case.source_sha256)
            executable.check_archive(task / "tests/fixtures.tar", case.suite_sha256)
            for script in executable.verifier_scripts(family):
                path = task / "tests" / script.name
                if (
                    path.is_symlink()
                    or not path.is_file()
                    or path.read_bytes() != script.read_bytes()
                ):
                    raise ValueError(
                        f"missing or stale {script.name}, regenerate both exports"
                    )
            history = (env / "history.jsonl").read_bytes()
            ids = key.get("ids")
            target = key.get("target")
            if (
                not isinstance(target, str)
                or not isinstance(ids, list)
                or any(type(i) is not int for i in ids)
                or expected.pop(target, None) != (history, ids)
            ):
                raise ValueError("unmatched history or action")
            yield family, task.name, hashlib.sha256(history).hexdigest()


def validate_budget(row):
    shells, seconds = native.budget(row["arm"])
    if (
        type(row["calls"]) is not int
        or not 0 <= row["calls"] <= shells
        or type(row["seconds"]) not in (int, float)
        or not math.isfinite(row["seconds"])
        or row["seconds"] < 0
    ):
        raise ValueError("invalid budget receipt")
    if "timed_out" in row and row["timed_out"] is not (row["seconds"] >= seconds):
        raise ValueError("inconsistent timeout")
    if row.get("invalid") is True and row.get("sealed_at") is None:
        return
    sealed = row["sealed_at"]
    if type(sealed) not in (int, float) or not (
        0 <= sealed <= row["seconds"] and sealed < seconds
    ):
        raise ValueError("unverified submission time")


def protocol(rows):
    versions = [row.get("protocol", "shell-v1") for row in rows]
    if (
        not versions
        or versions[0] not in ("shell-v1", native.PROTOCOL)
        or any(v != versions[0] for v in versions)
    ):
        raise ValueError("unknown or mixed submission protocols")
    return versions[0]


def receipt_study(row, number):
    """Check a declared assignment. A path alone gives no study identity."""
    if "study" not in row and "round" not in row:
        return None
    study = row.get("study")
    if (
        not isinstance(study, str)
        or not re.fullmatch("[0-9a-f]{64}", study)
        or type(row.get("round")) is not int
        or row["round"] != number
    ):
        raise ValueError("invalid receipt study or round")
    return study


def replay_key(row):
    """Reassigning or regrading the same solver attempt cannot create a trial."""
    return json.dumps(
        {
            k: v
            for k, v in row.items()
            if k not in (
                "verification", "grading_seconds", "recall_close_seconds",
                "round", "study", "request_trace_sha256",
            )
        },
        sort_keys=True,
    )


def diagnosis(row):
    """One result per validated view. A late stop never voids a timely seal."""
    if row.get("sealed_at") is None:
        return (
            "timeout" if row["seconds"] >= native.budget(row["arm"])[1] else "missing"
        )
    if row.get("invalid"):
        return "invalid"
    if row["arm"] == "evidence":
        return "complete" if row["evidence"] else "incomplete"
    if not row["regression"]:
        return "repair_failed" if row["canary"] else "repair_and_action_failed"
    return "passed" if row["canary"] else "wrong_action"


def outcome(row):
    validate_budget(row)
    invalid = row.get("invalid", False)
    if type(invalid) is not bool:
        raise ValueError("expected boolean invalid flag")
    if "verification" in row:
        if invalid:
            raise ValueError("invalid submission cannot have verifier observations")
        native.validate_verification(row["verification"], row["regression"])
    if invalid:
        if row.get("full") is not False or any(
            row.get(k) for k in ("common", "regression", "canary", "evidence")
        ):
            raise ValueError("contradictory invalid submission")
        return False, False
    if any(type(row[k]) is not bool for k in ("regression", "canary", "evidence")):
        raise ValueError("expected boolean checks")
    common = row["regression"] and row["canary"]
    strict = common and row["evidence"]
    if row["common"] is not common or row["full"] is not strict:
        raise ValueError("contradictory checks")
    return common, strict


def score(rows, digest, *, definition=None):
    """One independent pair per family in this edition, each with equal weight."""
    families = {}
    arms = set()
    seen = set()
    ready = True
    trials = []
    for family, view, row in rows:
        trials.append(row)
        arms.add(row["arm"])
        if row["arm"] not in ("candidate", "augmented") or row["sha256"] != digest:
            raise ValueError("wrong product")
        if row["view"] != view or view in seen:
            raise ValueError("missing or duplicated view")
        seen.add(view)
        common, strict = outcome(row)
        if type(row["interface_ok"]) is not bool:
            raise ValueError("missing interface check")
        ready &= row["interface_ok"]
        families.setdefault(family, []).append((common, strict, row["seconds"]))
    if len(arms) != 1 or any(len(pair) != 2 for pair in families.values()):
        raise ValueError("one access policy and complete pairs required")
    results = {
        f: dict(success=all(r[0] for r in pair), strict=all(r[1] for r in pair))
        for f, pair in families.items()
    }
    values = dict(
        paired_success=mean(int(r["success"]) for r in results.values()),
        paired_strict=mean(int(r["strict"]) for r in results.values()),
        solver_seconds=mean(r[2] for pair in families.values() for r in pair),
    )
    return observation(
        digest,
        ready,
        values,
        definition=definition,
        arm=arms.pop(),
        families=results,
        protocol=protocol(trials),
        outcomes={"L2": dict(Counter(map(diagnosis, trials)))},
    )


def observation(digest, ready, values, *, outcomes, definition=None, **details):
    spec = definition if definition is not None else load(Path(__file__).with_name("acceptance.json"))
    if "L1" not in outcomes:
        # Preserve standalone L2 reports. They cannot publish a joint observation.
        spec = dict(spec, metrics=[m for m in spec["metrics"] if m["metric"] in values])
    (primary,) = (m["metric"] for m in spec["metrics"] if m["primary"])
    candidate = "sha256:" + digest
    # Public tasks have already been exposed. Leave the independent confirmation
    # gate unverified even at 100%. Only LoopX owns ratchet state and promotion.
    observation = dict(
        candidate_ref=candidate,
        gate_results=[
            dict(gate_id="gate.panel", passed=True),
            dict(gate_id="gate.interface", passed=ready),
        ],
        metric_readings=[
            dict(metric_id=m["id"], candidate_ref=candidate, value=values[m["metric"]])
            for m in spec["metrics"]
        ],
    )
    return dict(
        scope="public_rehearsal",
        measured_layers=sorted(outcomes),
        outcomes=outcomes,
        primary_metric=primary,
        primary_score=values[primary],
        interface_ok=ready,
        **details,
        **values,
        bootstrap=spec,
        observation=observation,
    )


def engineering(entries, receipts, digest):
    expected = {receipts / family / name / "result" for family, name, _ in entries}
    if set(receipts.glob("*/*/result")) != expected:
        raise ValueError("expected one receipt for every preassigned view")
    return score(
        [
            (family, view, load(receipts / family / name / "result"))
            for family, name, view in entries
        ],
        digest,
    )


def retrieval(row, view, digest, ids):
    validate_budget(row)
    if (
        row["arm"] != "evidence"
        or row["view"] != view
        or row["sha256"] != digest
        or type(row["interface_ok"]) is not bool
    ):
        raise ValueError("wrong evidence product, history or interface")
    found = row["evidence_ids"]
    if found is not None and native.evidence_ids(json.dumps(found).encode()) is None:
        raise ValueError("malformed evidence receipt")
    complete = set(found or []) == set(ids)
    if row["invalid"] is not (found is None) or row["evidence"] is not complete:
        raise ValueError("inconsistent evidence verdict")
    return complete, len(set(found or []).intersection(ids)) / len(ids)


def _shell_output(row):
    data = row["shell_output"]
    if (
        not isinstance(data, dict)
        or set(data) != {"replies", "truncated", "chars", "utf8_bytes"}
        or any(type(n) is not int for n in data.values())
        or type(row.get("calls")) is not int
        or not 0 <= data["truncated"] <= data["replies"] <= row["calls"]
        # Only the last call can expire before send. That exit ends the loop.
        or row["calls"] - data["replies"] > int(row.get("timed_out") is True)
        or not (
            data["truncated"] * native.SHELL_OUTPUT_LIMIT
            <= data["chars"] <= data["replies"] * native.SHELL_OUTPUT_LIMIT
        )
        or not data["chars"] <= data["utf8_bytes"] <= 4 * data["chars"]
    ):
        raise ValueError("invalid shell output counts")
    return data


def metering(rows, rates):
    """Price observed tokens only when no known request is missing usage."""
    fields = (
        "prompt_cache_miss_tokens",
        "prompt_cache_hit_tokens",
        "completion_tokens",
    )
    totals = dict.fromkeys(fields, 0)
    missing_usage = False
    unresolved = untracked = 0
    close_times = []
    grading_seconds = 0.0
    timed = 0
    observed_shells = []
    for row in rows:
        if "shell_output" in row:
            observed_shells.append(_shell_output(row))
        if "recall_close_seconds" in row:
            elapsed = row["recall_close_seconds"]
            if type(elapsed) not in (int, float) or not 0 <= elapsed < math.inf:
                raise ValueError("invalid recall close time")
            close_times.append(elapsed)
        if "grading_seconds" in row:
            elapsed = row["grading_seconds"]
            if type(elapsed) not in (int, float) or not 0 <= elapsed < math.inf:
                raise ValueError("invalid grading time")
            timed += 1
            grading_seconds += elapsed
        if "request_attempts" in row or "usage_responses" in row:
            attempts = row.get("request_attempts")
            responses = row.get("usage_responses")
            if (
                type(attempts) is not int
                or type(responses) is not int
                or not 0 <= responses <= attempts
            ):
                raise ValueError("inconsistent solver attempt counts")
            unresolved += attempts - responses
        else:
            untracked += 1
        usage = row.get("tokens")
        if usage is None and rates is None:
            missing_usage = True
            continue
        if (
            not isinstance(usage, dict)
            or any(
                type(usage.get(k)) is not int or usage[k] < 0
                for k in (*fields, "prompt_tokens")
            )
            or usage["prompt_tokens"] != usage[fields[0]] + usage[fields[1]]
        ):
            raise ValueError("missing or inconsistent token accounting")
        for field in fields:
            totals[field] += usage[field]
    cost = None
    if rates is not None:
        if len(rates) != 3 or not all(math.isfinite(r) and r >= 0 for r in rates):
            raise ValueError("expected three non-negative rates")
        if not unresolved:
            cost = sum(totals[k] * r for k, r in zip(fields, rates)) / 1_000_000
    return dict(
        tokens=None if missing_usage else totals,
        estimated_cost=cost,
        unresolved_attempts=unresolved,
        untracked_rows=untracked,
        recall_close_timed_rows=len(close_times),
        observed_recall_close_seconds=sum(close_times) if close_times else None,
        shell_output_rows=len(observed_shells),
        observed_shell_output={
            key: sum(item[key] for item in observed_shells) for key in observed_shells[0]
        } if observed_shells else None,
        grading_timed_rows=timed,
        observed_grading_seconds=grading_seconds if timed else None,
    )


def _journal_matches(path, row):
    """Check instrumented trials against their private transport records."""

    def events(name):
        log = path.with_name(name)
        if not log.exists():
            return []
        with log.open(encoding="utf-8") as stream:
            return [json.loads(line, object_pairs_hook=bench.unique) for line in stream]

    try:
        responses = events("usage")
        if "request_attempts" not in row:
            # Older solvers wrote usage without attempt numbers or digests.
            # Missing attempt files must not hide a newer response journal.
            return (
                "request_trace_sha256" not in row
                and not path.with_name("attempt").exists()
                and all(
                    isinstance(event, dict)
                    and "attempt" not in event
                    and "request_sha256" not in event
                    for event in responses
                )
            )
        attempts = events("attempt")
        if (
            len(attempts) != row["request_attempts"]
            or len(responses) != row["usage_responses"]
        ):
            return False
        bound = "request_trace_sha256" in row
        trace = hashlib.sha256()
        for number, event in enumerate(attempts, 1):
            if type(event["attempt"]) is not int or event["attempt"] != number:
                return False
            if ("request_sha256" in event) != bound:
                return False
            if bound:
                digest = event["request_sha256"]
                if not re.fullmatch("[0-9a-f]{64}", digest):
                    return False
                trace.update(digest.encode("ascii"))
        if bound and trace.hexdigest() != row["request_trace_sha256"]:
            return False
        previous = 0
        for event in responses:
            number = event["attempt"]
            if (
                type(number) is not int
                or not previous < number <= len(attempts)
                or event["model"] != row["model"]
                or ("request_sha256" in event) != bound
                or event.get("request_sha256") != attempts[number - 1].get("request_sha256")
            ):
                return False
            previous = number
        observed = metering([{"tokens": e["usage"]} for e in responses], None)["tokens"]
        return observed is not None and observed == metering([row], None)["tokens"]
    except (KeyError, TypeError, ValueError, OSError, RecursionError):
        # A damaged operator log cannot invalidate an engineering verdict.
        return False


def checked_cost(cost, trials):
    mismatches = unbound = 0
    for path, row in trials:
        mismatches += not _journal_matches(path, row)
        unbound += "request_trace_sha256" not in row
    return dict(
        cost,
        journal_mismatches=mismatches,
        rows_without_request_trace=unbound,
        estimated_cost=None if mismatches else cost["estimated_cost"],
    )


def check_receipt_slots(root, expected):
    """Reject extra work even when a retry has filled every assigned slot."""
    # An interrupted trial can leave only a transport journal.
    for path in root.rglob("*"):
        if path.name == "result" or (
            path.name in ("attempt", "usage") and path.is_file()
        ):
            if path.with_name("result") not in expected:
                raise ValueError("unassigned receipt or transport journal")


def combined(exports, receipts, digest, entries, repeats, rates=None):
    """Match within each round before averaging. Never pool best attempts."""
    if repeats < 1:
        raise ValueError("positive repeats required")
    layers = {"L1": "evidence", "L2": "candidate"}
    expected = {
        receipts / str(i) / layer / f / name / "result": (arm, i, f"{f}/{name}")
        for i in range(1, repeats + 1)
        for f, name, _ in entries
        for layer, arm in layers.items()
    }
    check_receipt_slots(receipts, expected)
    if not all(path.is_file() for path in expected):
        raise ValueError("expected exactly the assigned trials")
    rows = {slot: load(path) for path, slot in expected.items()}
    report = combined_rows(exports, rows, digest, entries, repeats, rates)
    for layer, cost in report["costs"].items():
        trials = (
            (p, rows[slot]) for p, slot in expected.items() if slot[0] == layers[layer]
        )
        report["costs"][layer] = checked_cost(cost, trials)
    return report


def combined_rows(exports, rows, digest, entries, repeats, rates, *, definition=None):
    """Use the same solver results for matched contrasts and layer diagnostics."""
    lanes = {"L1": [], "L2": []}
    seen = set()
    settings = set()
    studies = set()
    ready = True
    pairs, views, rounds = [], [], []
    for i in range(1, repeats + 1):
        matched, found = [], {}
        for family, name, view in entries:
            key = f"{family}/{name}"
            first, second = rows["evidence", i, key], rows["candidate", i, key]
            matched.append((family, view, second))
            for layer, row in (("L1", first), ("L2", second)):
                lanes[layer].append(row)
                settings.add((row["model"], row["effort"]))
                studies.add(receipt_study(row, i))
                if len(studies) != 1:
                    raise ValueError("mixed receipt studies or missing assignment")
                signature = replay_key(row)
                if signature in seen:
                    raise ValueError("replayed receipt")
                seen.add(signature)
            ids = load(exports / family / name / "tests/key.json")["ids"]
            complete, recall = retrieval(first, view, digest, ids)
            ready &= first["interface_ok"]
            views.append((complete, recall, first["seconds"]))
            found[family] = found.get(family, 0) + int(complete)
        report = score(matched, digest, definition=definition)
        if report["arm"] != "candidate":
            raise ValueError("joint trials require product-only access")
        ready &= report["interface_ok"]
        results = report["families"]
        for family, pair in results.items():
            pair["complete_views"] = found[family]
            pair["retrieved"] = found[family] == 2
            pair["joint"] = pair["retrieved"] and pair["success"]
        pairs.extend(results.values())
        rounds.append(
            dict(round=i, families=results, solver_seconds=report["solver_seconds"])
        )
    if len(settings) != 1 or not all(
        isinstance(v, str) and v.strip() for v in next(iter(settings))
    ):
        raise ValueError("expected one solver model and effort")
    model, effort = settings.pop()
    values = dict(
        joint_success=mean(p["joint"] for p in pairs),
        evidence_complete=mean(v[0] for v in views),
        evidence_recall=mean(v[1] for v in views),
        retrieval_seconds=mean(v[2] for v in views),
        paired_success=mean(p["success"] for p in pairs),
        paired_strict=mean(p["strict"] for p in pairs),
        solver_seconds=mean(r["solver_seconds"] for r in rounds),
    )
    return observation(
        digest,
        ready,
        values,
        definition=definition,
        arm="candidate",
        rounds=rounds,
        receipt_study=studies.pop(),
        protocol=protocol(lanes["L1"] + lanes["L2"]),
        outcomes={
            lane: dict(Counter(map(diagnosis, rows))) for lane, rows in lanes.items()
        },
        rates_per_million=rates,
        costs={k: metering(v, rates) for k, v in lanes.items()},
        model=model,
        effort=effort,
        views=len(views),
        pairs=len(pairs),
    )


def evaluate(exports, receipts, run, loopx=None, repeats=None, rates=None, *, expect_assignment=None):
    if rates is not None and repeats is None:
        raise ValueError("rates require a two-layer report")
    entries = list(panel(exports))
    digest = frozen(run, expect_assignment=expect_assignment)
    report = (
        engineering(entries, receipts, digest)
        if repeats is None
        else combined(exports, receipts, digest, entries, repeats, rates)
    )
    if loopx:
        owner = (loopx / "loopx/control_plane/goals/acceptance_tree.ts").resolve()
        script = """
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const { bootstrapAcceptanceTree, evaluateAcceptanceTree } = await import(pathToFileURL(process.argv[1]));
const { bootstrap, observation } = JSON.parse(readFileSync(0, 'utf8'));
const tree = bootstrapAcceptanceTree({goal_id: 'sessionbench', ...bootstrap});
if (bootstrap.metrics.some(m => m.composition && !tree.metrics.find(t => t.id === m.id)?.composition))
  throw new Error("LoopX checkout lacks metric composition support");
console.log(JSON.stringify(evaluateAcceptanceTree(tree, observation)));
"""
        report["tree"] = json.loads(
            subprocess.check_output(
                [
                    "node",
                    "--experimental-transform-types",
                    "--input-type=module",
                    "-e",
                    script,
                    str(owner),
                ],
                input=json.dumps(report).encode(),
                timeout=30,
            )
        )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--rates",
        nargs=3,
        type=float,
        metavar=("MISS", "HIT", "OUTPUT"),
        help="Single tariff per million tokens in the operator's chosen currency",
    )
    parser.add_argument("--expect-assignment", help="Builder label from the operator roster")
    for name in ("exports", "receipts", "run"):
        parser.add_argument(name, type=Path)
    parser.add_argument(
        "--repeats",
        type=int,
        help="Score both layers from numbered rounds. Omit for legacy L2 only.",
    )
    parser.add_argument(
        "--loopx",
        type=Path,
        help="Trusted LoopX checkout for in-memory AcceptanceTree evaluation",
    )
    print(json.dumps(evaluate(**vars(parser.parse_args())), indent=2))
