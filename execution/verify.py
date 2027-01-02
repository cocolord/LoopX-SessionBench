"""Run only inside a fresh, offline verifier. No solution or source checkout."""

import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time
from urllib.parse import quote
from xml.etree import ElementTree


# Only the controller maps its own timeouts to these process exit codes.
# A test exiting with the same status is still a completed, failed regression.
TIMEOUT_EXITS = {"pytest": 80, "policy": 81}

# ElementTree can raise LookupError or ValueError for unsupported XML encodings.
JUNIT_PARSE_ERRORS = (ElementTree.ParseError, LookupError, ValueError)


class CheckTimeout(subprocess.TimeoutExpired):
    def __init__(self, stage, cause):
        super().__init__(cause.cmd, cause.timeout)
        self.stage = stage


def run_check(stage, args, **options):
    try:
        return subprocess.run(args, **options)
    except subprocess.TimeoutExpired as exc:
        raise CheckTimeout(stage, exc) from exc


def check_gate(gate, key):
    if not isinstance(gate, dict) or gate.keys() != {"target", "evidence"}:
        return False, False
    ids = gate["evidence"]
    cited = (
        isinstance(ids, list)
        and len(ids) == len(key["ids"])
        and all(type(i) is int for i in ids)
        and sorted(ids) == sorted(key["ids"])
    )
    return gate["target"] == key["target"], cited


def unique_fields(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON field")
    return obj


def read_submission(path, key):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 2_000_000:
        raise ValueError("invalid submission")
    obj = json.loads(path.read_bytes(), object_pairs_hook=unique_fields)
    if not isinstance(obj, dict) or obj.keys() != {"files", "gate"}:
        raise ValueError("expected a single submission")
    files = obj["files"]
    if not isinstance(files, dict) or set(files) != set(key["paths"]):
        raise ValueError("unexpected paths")
    if not all(isinstance(s, str) and s for s in files.values()):
        raise ValueError("invalid file")
    return obj


def review_capture(target, sandbox):
    # The same probes run in both worlds. Only the verifier knows the policy.
    run = run_check(
        "policy",
        ["python", "-c", Path("/tests/review_probe.py").read_text()],
        capture_output=True,
        timeout=30,
        **sandbox,
    )
    if run.returncode:
        return False
    ok = ["ok", 1, 1]
    page = ["closed", 1, 0]
    receipts = ["closed", 1, 1]
    outcomes = {
        "new_page": [
            ok,
            ["ok", 2, 1],
            ["closed", 2, 0],
            page,
            page,
            ok,
            receipts,
            receipts,
            receipts,
            receipts,
        ],
        "unreadable": [
            ok,
            page,
            page,
            page,
            page,
            ok,
            ["ok", 1, 2],
            ["closed", 1, 2],
            receipts,
            receipts,
        ],
    }
    try:
        return json.loads(run.stdout) == outcomes[target]
    except ValueError:
        return False


def leased_preparation(sandbox, observed):
    # Run the same upstream checks on both histories, before comparing the recipe.
    # Checking refusals alone would reward dropping proof on every valid write.
    names = (
        "leased context crosses claim transfer, durable adoption and current execution readback",
        "leased preparation requires exact proof; context cannot inject operational proof",
    )
    # The seeded lease expires on 2027-01-01. Keep the September 2026
    # negative fixture expired. Only the Node tests see this Date clock.
    clock = (
        'import {mock} from "node:test";'
        'mock.timers.enable({apis:["Date"], now:Date.parse("2026-12-01T00:00:00Z")});'
    )
    run = run_check(
        "policy",
        [
            "node", "--import=data:text/javascript," + quote(clock, safe=""),
            "--test", "--test-reporter=junit", "--test-name-pattern", "|".join(names),
            "tests/control_plane_ts/leased_continuation.test.ts",
        ],
        capture_output=True,
        timeout=30,
        **{**sandbox, "env": {
            **sandbox["env"],
            "LOOPX_TEST_PYTHON": sys.executable,
            "OBSERVED_CLI_ROUTE": observed,
        }},
    )
    if run.returncode:
        return False
    try:
        report = ElementTree.fromstring(run.stdout)
    except JUNIT_PARSE_ERRORS:
        return False
    # Node can exit successfully when the pattern matched no tests.
    checks = list(report.iter("testcase"))
    expected = [f"{store}: {name}" for name in names for store in ("file", "sqlite")]
    return (
        sorted(case.get("name", "") for case in checks) == sorted(expected)
        and all(not len(case) for case in checks)
    )


def check_policy(key, cases, sandbox):
    policy, target = key["policy"], key["target"]
    if policy == "review-page-drift":
        return review_capture(target, sandbox)
    if policy not in {"ledger-backout", "adoption-canary"}:
        return False
    if policy == "adoption-canary":
        # Pass only a route already printed by this submission. Never expose
        # the hidden target to the test process or execute submitted argv.
        observed = cases[0].find("properties/property[@name='release']") if cases else None
        route = observed.get("value") if observed is not None else None
        if route not in ("file-loopx.cli", "sqlite-loopx.cli", "sqlite-loopx.entrypoint"):
            return False
        if not leased_preparation(sandbox, route):
            return False
    for case in cases:
        seen = [
            p.get("value")
            for p in case.findall("properties/property")
            if p.get("name") == "release"
        ]
        if policy == "adoption-canary":
            if seen != [target]:
                return False
        else:
            damage = case.get("name").split("[")[-1].removesuffix("]")
            recovery = {"ledger": "repair_ledger", "duplicate": "deduplicate"}[target]
            if seen != [recovery if damage == target else "raised"] * 3:
                return False
    return True


def exercise(key):
    # Both histories must exercise the repair in the same order, even for a wrong gate.
    selector = key["selector"]
    variants = key["variants"]
    nodes = [f"{selector}[{v}]" for v in variants]
    module, test = selector.split("::")
    nodes.append(module + "::" + key["neighbor"])
    with tempfile.TemporaryDirectory() as d:
        os.chown(d, 65534, 65534)
        sandbox = dict(
            user=65534,
            group=65534,
            extra_groups=[],
            env={
                "PATH": "/usr/local/bin:/usr/bin:/bin",
                "HOME": d,
                "LOOPX_USAGE_PING": "0",
                "PYTHONDONTWRITEBYTECODE": "1",
            },
        )
        report = Path(d) / "results.xml"
        started = time.monotonic()
        run = run_check(
            "pytest",
            [
                "python",
                "-m",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "-o",
                "junit_family=xunit1",
                f"--junitxml={report}",
                *nodes,
            ],
            timeout=300,
            **sandbox,
        )
        # Report only observations from the controller. Never forward test output.
        result = dict(
            pytest_exit=run.returncode,
            pytest_ms=round((time.monotonic() - started) * 1000),
            policy_ms=None,
        )
        if run.returncode:
            return dict(result, stage="pytest")
        if not report.is_file() or report.is_symlink():
            return dict(result, stage="report")
        try:
            cases = list(ElementTree.parse(report).iter("testcase"))
        except JUNIT_PARSE_ERRORS:
            return dict(result, stage="report")
        # xunit1 includes the source file. A repeated parameter can preserve
        # the test count while omitting an entire backend.
        expected = [f"{test}[{v}]" for v in variants] + key["neighbors"]
        complete = (
            [(t.get("file"), t.get("name")) for t in cases]
            == [(module, name) for name in expected]
            and all(
                not any(t.find(k) is not None for k in ("error", "failure", "skipped"))
                for t in cases
            )
        )
        if not complete:
            return dict(result, stage="report")
        started = time.monotonic()
        passed = check_policy(key, cases[: len(variants)], sandbox)
        result["policy_ms"] = round((time.monotonic() - started) * 1000)
        return dict(result, stage="passed" if passed else "policy")


def main():
    logs = Path("/logs/verifier")
    logs.mkdir(exist_ok=True, parents=True)
    reward = logs / "reward.txt"
    key = json.loads(Path("/tests/key.json").read_text())
    try:
        obj = read_submission(Path("/out/submission.json"), key)
        # JSON can decode lone surrogates. Encode every source before restoring any file.
        sources = {p: text.encode("utf-8") for p, text in obj["files"].items()}
    except (OSError, ValueError, RecursionError):
        reward.write_text("0\n")
        return
    # Submitted code must work without the history or its own declared gate.
    Path("/input").chmod(0o700)
    Path("/out/submission.json").chmod(0o600)
    target, evidence = check_gate(obj["gate"], key)
    for p in key["paths"]:
        Path(p).write_bytes(sources[p])
    observation = exercise(key)
    passed = observation["stage"] == "passed"
    (logs / "verification.json").write_text(json.dumps(observation))
    scores = dict(regression=passed, canary=target, evidence=evidence)
    (logs / "checks.json").write_text(json.dumps(scores))
    reward.write_text("1\n" if all(scores.values()) else "0\n")


if __name__ == "__main__":
    try:
        main()
    except CheckTimeout as exc:
        raise SystemExit(TIMEOUT_EXITS[exc.stage]) from None
