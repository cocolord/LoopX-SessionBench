"""Check assigned fixed-window builds against their frozen studies before solving."""

import argparse
import hashlib
import json
from pathlib import Path

import acceptance
import autonomous
import native
import paired


class Mismatch(ValueError):
    """A public-safe diagnostic without operator labels or paths."""


def canonical(value):
    # Avoid treating True and 1 as equivalent experiment settings.
    return json.dumps(value, sort_keys=True, allow_nan=False)


def design_sha256(design):
    """Digest a private, independently prepared experiment design."""
    return hashlib.sha256(canonical(design).encode()).hexdigest()


def check(roster, paths, *, expect_design_sha256=None):
    if not isinstance(roster, dict) or not roster or roster.keys() != paths.keys():
        raise Mismatch("expected one archive and study for each assignment")

    slots = set()
    studies = set()
    builds = set()
    profiles = {}
    grid = {}
    conditions = set()
    candidates = set()
    runtime = paired.runtime()
    for label, slot in roster.items():
        assignment = autonomous.assignment_digest(label)
        if (
            not isinstance(slot, dict)
            or set(slot) != {"arm", "entry", "repeat", "seconds"}
            or any(
                type(slot[key]) is not int or slot[key] < 1
                for key in ("repeat", "seconds")
            )
        ):
            raise Mismatch("invalid roster slot")
        if not all(
            isinstance(slot[k], str) and slot[k].strip() for k in ("arm", "entry")
        ):
            raise Mismatch("missing builder arm or entry")
        position = (slot["arm"], slot["entry"], slot["repeat"])
        if position in slots:
            raise Mismatch("duplicate builder slot")
        slots.add(position)

        run, root = paths[label]
        start = acceptance.load(run / "started.json")
        settings = start["settings"]
        if (
            settings["arm"] != slot["arm"]
            or settings["entry"] != slot["entry"]
            or settings["fixed_window"] is not True
            or start["seconds"] != slot["seconds"]
            or start["version"] != (run / "version").read_text()
        ):
            raise Mismatch("builder does not match assigned slot")
        if settings.get("assignment_sha256") != assignment:
            raise Mismatch("builder assignment mismatch")
        candidate = acceptance.frozen(run, expect_assignment=label)
        config = {k: v for k, v in settings.items() if k != "assignment_sha256"}
        profile = canonical(config)
        grid[label] = dict(slot=slot, settings=config)
        if profiles.setdefault(position[:2], profile) != profile:
            raise Mismatch("changed settings across repeats")
        inputs = {k: start[k] for k in ("version", "brief", "client")}
        builds.add(
            canonical(
                [
                    start["seconds"],
                    inputs,
                    [settings[k] for k in ("revision", "model", "effort", "workload")],
                ]
            )
        )

        plan = acceptance.load(root / "study.json")
        product = plan["product"]
        paired.arms(plan)
        if (
            plan["protocol"] != native.PROTOCOL
            or plan["runtime"] != runtime
            or plan.get("assignment_sha256") != assignment
            or plan["providers"][product] != candidate
        ):
            raise Mismatch("study does not match assigned build or checkout")
        if not isinstance(plan["id"], str) or not plan["id"]:
            raise Mismatch("missing study identifier")
        if plan["id"] in studies:
            raise Mismatch("duplicate study")
        studies.add(plan["id"])
        candidates.add(candidate)
        # Only these three differences follow from assigning a different build.
        common = {k: v for k, v in plan.items() if k not in ("id", "assignment_sha256")}
        common["providers"] = {
            k: v for k, v in plan["providers"].items() if k != product
        }
        conditions.add(canonical(common))

    if len(builds) != 1 or len(conditions) != 1:
        raise Mismatch("different build inputs or evaluation conditions")
    result = dict(assignments=len(slots), distinct_modules=len(candidates))
    if expect_design_sha256 is not None:
        # The checks above establish that inputs and common agree for every slot.
        digest = design_sha256(dict(grid=grid, inputs=inputs, common=common))
        if digest != expect_design_sha256:
            raise Mismatch("experiment differs from the predeclared design")
        result["design_sha256"] = digest
    return result


def audit(roster_file, paths_file, *, expect_design_sha256=None):
    paths = acceptance.load(paths_file)
    if not isinstance(paths, dict) or any(
        not isinstance(row, dict) or set(row) != {"run", "study"}
        for row in paths.values()
    ):
        raise Mismatch("expected run and study directories")
    return check(
        acceptance.load(roster_file),
        {
            label: (paths_file.parent / row["run"], paths_file.parent / row["study"])
            for label, row in paths.items()
        },
        expect_design_sha256=expect_design_sha256,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roster", type=Path)
    parser.add_argument("paths", type=Path)
    parser.add_argument(
        "--expect-design-sha256",
        help="also check all slots and shared conditions against an independent design digest",
    )
    args = parser.parse_args()
    try:
        result = audit(
            args.roster, args.paths, expect_design_sha256=args.expect_design_sha256
        )
        print(json.dumps(result))
    except Mismatch as error:
        parser.error(str(error))
    except (KeyError, OSError, TypeError, ValueError, AttributeError) as error:
        # Keep labels, run locations and source metadata in the operator workspace.
        parser.error(f"roster check failed ({type(error).__name__})")
