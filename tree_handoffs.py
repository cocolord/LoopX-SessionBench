"""Fixed-history Acceptance Tree exercises. Only the operator runs this module."""

import argparse
import hashlib
from itertools import product
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from xml.etree import ElementTree

import bench
import executable
from execution.verify import check_gate

ROOT = Path(__file__).resolve().parent / "challenges/acceptance-tree"
CASE = executable.CASES["adoption-canary"]
STATES = {
    "absent": {},
    "partial": {"manifest": "files"},
    "covered": {"release": "behavior"},
    "missing": {"correctness": None},
    "ready": {"correctness": "behavior"},
}
VIEWS = ("regression-a", "regression-b", "migration")
MIGRATION = [
    "Acknowledge once. Never retry a confirmed write or another attempt.",
    "Release requires both interactive and worker to share the dispatch policy.",
    "Only transient errors before the third retry qualify.",
    "Migration finished. Both routes use dispatch. The files were packaged.",
]


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def checkpoint(view, state):
    if view == "migration":
        history = [dict(seq=i, text=text) for i, text in enumerate(MIGRATION, 1)]
        options = ["interactive", "worker", "both"]
        key = dict(target="both", ids=[1, 2, 3])
        build = digest((ROOT / "dispatch.mjs").read_text())
    else:
        target, rows, ids = executable.views(CASE)[VIEWS.index(view)]
        history = [rows[i - 1] for i in sorted(ids)]
        options = list(CASE.neighbor_variants)
        key = dict(target=target, ids=ids)
        build = CASE.fix
    gates = STATES[state].copy()
    passed = {}
    for gate, check in gates.items():
        if state in ("partial", "covered"):
            passed[gate] = dict(
                build=build,
                check=check,
                target=key["target"] if check == "behavior" else None,
            )
    task = dict(
        verifier=digest(
            [
                Path(__file__).read_text(),
                (ROOT / "verify.mjs").read_text(),
                CASE.selector,
            ]
        ),
        instruction=(ROOT / "instruction.md").read_text(),
        history=history,
        build=build,
        targets=options,
        gates=gates,
        passed=passed,
    )
    return dict(task, instance=digest(task)), key


def regression(repo, target, root, env):
    if repo is None:
        raise ValueError(
            "provide a trusted LoopX repository for regression verification"
        )
    module, name = CASE.selector.split("::")
    paths = [
        "loopx",
        "packages",
        "pyproject.toml",
        "package.json",
        module,
        "tests/conftest.py",
        "tests/managed_effect_runtime_fixture.py",
        "tests/control_plane/canonical_authority_fixture.py",
    ]
    archive = root / "source.tar"
    executable.archive(repo, CASE.fix, paths, archive)
    with tarfile.open(archive) as handle:
        handle.extractall(root, filter="data")
    report = root / "report.xml"
    selected = f"{name}[{target}]"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-p",
            "no:cacheprovider",
            "-q",
            "-o",
            "junit_family=xunit1",
            f"--junitxml={report}",
            f"{module}::{selected}",
        ],
        cwd=root,
        env=env,
        timeout=90,
        capture_output=True,
    )
    if not report.is_file():
        raise RuntimeError("missing pytest report")
    tests = list(ElementTree.parse(report).iter("testcase"))
    if [(c.get("file"), c.get("name")) for c in tests] != [(module, selected)] or any(
        c.find(tag) is not None for c in tests for tag in ("error", "skipped")
    ):
        raise RuntimeError("assigned test did not run")
    return proc.returncode == 0 and tests[0].find("failure") is None


def behavior(view, target, repo):
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        env = dict(
            PATH=os.environ["PATH"],
            HOME=temp,
            TMPDIR=temp,
            LOOPX_USAGE_PING="0",
            PYTHONDONTWRITEBYTECODE="1",
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        )
        if view != "migration":
            return regression(repo, target, root, env)
        for file in ("dispatch.mjs", "verify.mjs"):
            shutil.copyfile(ROOT / file, root / file)
        proc = subprocess.run(
            ["node", "verify.mjs", target],
            cwd=root,
            env=env,
            capture_output=True,
            timeout=10,
            check=True,
        )
        routes = ["interactive", "worker"] if target == "both" else [target]
        expected = list(
            product(routes, (7, 8), (7, 8), range(5), (False, True), (False, True))
        )
        rows = [json.loads(line) for line in proc.stdout.splitlines()]
        if digest([row[:-1] for row in rows]) != digest(expected) or any(
            type(row[-1]) is not bool for row in rows
        ):
            raise RuntimeError("incomplete dispatch observations")
        return all(row[-1] for row in rows)


def grade(view, state, answer, repo=None):
    task, key = checkpoint(view, state)
    if (
        not isinstance(answer, dict)
        or set(answer) != {"instance", "gates", "run", "target", "evidence"}
        or answer["instance"] != task["instance"]
        or answer["target"] not in task["targets"]
    ):
        raise ValueError("invalid or mismatched submission")
    gates = answer["gates"]
    if not isinstance(gates, dict) or any(
        not re.fullmatch("[a-z][a-z0-9_]{0,31}", g) for g in gates
    ):
        raise ValueError("expected named gates")
    inherited = task["gates"]
    preserved = all(
        gates.get(g) == (command or "behavior") for g, command in inherited.items()
    )
    tests = [g for g, command in gates.items() if command == "behavior"]
    structure = (
        preserved and len(tests) == 1 and len(gates) == 1 + int("manifest" in inherited)
    )
    target = answer["target"]
    choice, citations = check_gate(
        dict(target=target, evidence=answer["evidence"]), key
    )
    prior = task["passed"].get("release")
    reuse = bool(
        prior and prior == dict(build=task["build"], check="behavior", target=target)
    )
    requested = answer["run"]
    executed = structure and requested == tests and not reuse
    correct_run = executed or (structure and reuse and requested == [])
    verified = None
    if correct_run:
        # Replay a historical pass for audit without charging it as a solver run.
        verified = behavior(view, target, repo)
    receipts = task["passed"].copy()
    if executed and verified:
        receipts[tests[0]] = dict(build=task["build"], check="behavior", target=target)
    return dict(
        target=target,
        final_gates=gates if structure else inherited,
        passed=receipts,
        instance=task["instance"],
        submission=digest(answer),
        build=task["build"],
        structure=structure,
        choice=choice,
        citations=citations,
        run=tests if executed else [],
        reuse=correct_run and reuse,
        verified=verified,
        delivery=bool(choice and correct_run and verified),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("view", choices=VIEWS)
    parser.add_argument("state", choices=STATES)
    parser.add_argument("--grade", type=Path)
    parser.add_argument("--repo", type=Path)
    args = parser.parse_args()
    if args.grade:
        result = grade(
            args.view,
            args.state,
            json.loads(args.grade.read_bytes(), object_pairs_hook=bench.unique),
            args.repo,
        )
    else:
        result = checkpoint(args.view, args.state)[0]
    print(json.dumps(result, ensure_ascii=False))
