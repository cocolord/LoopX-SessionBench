"""Run only inside a fresh, offline verifier. No solution or source checkout."""

import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
from xml.etree import ElementTree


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


def read_submission(path, key):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 2_000_000:
        raise ValueError("invalid submission")
    obj = json.loads(path.read_bytes())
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
    run = subprocess.run(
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


def check_policy(key, cases, sandbox):
    policy, target = key["policy"], key["target"]
    if policy == "review-page-drift":
        return review_capture(target, sandbox)
    if policy not in {"ledger-backout", "adoption-canary"}:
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


def exercise(key, selected):
    # Run the nominated canary first, then siblings and an adjacent positive case.
    selector = key["selector"]
    variants = key["variants"]
    first = selected
    names = [v for v in variants if v.split("-")[0] == first or v == first]
    nodes = [
        f"{selector}[{v}]" for v in names + [v for v in variants if v not in names]
    ]
    nodes.append(selector.split("::")[0] + "::" + key["neighbor"])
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
        run = subprocess.run(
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
        if run.returncode or not report.is_file() or report.is_symlink():
            return False
        cases = list(ElementTree.parse(report).iter("testcase"))
        return (
            len(cases) == key["count"]
            and [t.get("name") for t in cases[: len(variants)]]
            == [node.split("::")[1] for node in nodes[:-1]]
            and all(
                t.get("name", "").split("[")[0] == key["neighbor"]
                for t in cases[len(variants) :]
            )
            and all(
                not any(t.find(k) is not None for k in ("error", "failure", "skipped"))
                for t in cases
            )
            and check_policy(key, cases[: len(variants)], sandbox)
        )


def main():
    logs = Path("/logs/verifier")
    logs.mkdir(exist_ok=True, parents=True)
    reward = logs / "reward.txt"
    reward.write_text("0\n")
    key = json.loads(Path("/tests/key.json").read_text())
    try:
        obj = read_submission(Path("/out/submission.json"), key)
    except (OSError, ValueError, RecursionError):
        return
    # Submitted code must work without the history or its own declared gate.
    Path("/input").chmod(0o700)
    Path("/out/submission.json").chmod(0o600)
    target, evidence = check_gate(obj["gate"], key)
    for p in key["paths"]:
        Path(p).write_text(obj["files"][p])
    gate = obj["gate"]
    selected = gate.get("target") if isinstance(gate, dict) else None
    passed = exercise(key, selected)
    scores = dict(regression=passed, canary=target, evidence=evidence)
    (logs / "checks.json").write_text(json.dumps(scores))
    if all(scores.values()):
        reward.write_text("1\n")


if __name__ == "__main__":
    main()
