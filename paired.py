"""Matched L2 comparisons with optional L1 evidence trials. No model calls or promotion."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import secrets
from statistics import mean
import subprocess

import acceptance
import autonomous
import executable
import native

CONTROLS = ("state", "free", "oracle", "bm25", "sess", "obelisk")
TRACKS = {"candidate": "stateless", "indexed": "persistent", "augmented": "exploratory"}


def arms(plan):
    product = plan.get("product")
    if product not in TRACKS:
        raise ValueError("unknown study product")
    if type(plan.get("two_layer", False)) is not bool:
        raise ValueError("invalid two-layer setting")
    if plan.get("two_layer"):
        if product != "candidate":
            raise ValueError("two layers require the stateless candidate")
        return (*CONTROLS, product, "evidence")
    return (*CONTROLS, product)


def digest(root, paths):
    return _digest_with_manifest(root, paths)[0]


def _digest_with_manifest(root, paths):
    manifest = {}
    for path in sorted(paths):
        with path.open("rb") as stream:
            manifest[str(path.relative_to(root))] = hashlib.file_digest(
                stream, "sha256"
            ).hexdigest()
    revision = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return revision, manifest


def fixture(task):
    return digest(
        task,
        [
            task / "instruction.md",
            *(
                p
                for folder in ("environment", "tests")
                for p in (task / folder).rglob("*")
                if p.is_file()
            ),
        ],
    )


def provider(arm, source):
    if arm == "sess":
        return subprocess.check_output(
            ["git", "-C", source, "rev-parse", "HEAD"], text=True
        ).strip()
    if arm == "obelisk":
        return digest(source, (p for p in source.rglob("*") if p.is_file()))
    if arm in TRACKS:
        return hashlib.sha256(autonomous.snapshot(source)).hexdigest()
    return None


def runtime():
    return _runtime_inputs()[0]


def _runtime_inputs():
    paths = (
        "native.py",
        "executable.py",
        "paired.py",
        "acceptance.py",
        "autonomous.py",
        "build_retriever.py",
        "flash_solver.py",
        "bench.py",
        "execution/query.py",
        "execution/recall.mjs",
        "execution/recall.py",
        "loopx_session.mjs",
        "obelisk_baseline.py",
    )
    # An old export can still match its own study even when the current
    # checkout would reject it at report time. Bind the export inputs too.
    kit = {executable.KIT / name for name in executable.SOLVER_FILES}
    for family in executable.CASES:
        kit.update(executable.verifier_scripts(family))
    files = [native.ROOT / p for p in paths]
    files.extend(native.ROOT / p.relative_to(executable.HERE) for p in kit)
    code, manifest = _digest_with_manifest(native.ROOT, files)
    # Keep the exact bytes covered by the digest for every round of the report.
    definition = (native.ROOT / "acceptance.json").read_bytes()
    revision = hashlib.sha256(bytes.fromhex(code) + definition).hexdigest()
    return revision, definition, manifest["execution/query.py"]


def panel_views(exports, entries):
    views = {}
    for family, name, view in entries:
        views[f"{family}/{name}"] = dict(
            view=view, fixture=fixture(exports / family / name)
        )
    return views


def freeze(
    exports,
    run,
    lineages,
    repeats,
    model,
    effort,
    rates,
    sources,
    *,
    product="candidate",
    two_layer=False,
    expect_assignment=None,
):
    if set(sources) - {"sess", "obelisk"}:
        raise ValueError("invalid provider")
    arms(dict(product=product, two_layer=two_layer))
    views = panel_views(exports, acceptance.panel(exports))
    if (
        set(lineages) != {k.split("/")[0] for k in views}
        or not all(isinstance(v, str) and v.strip() for v in lineages.values())
        or type(repeats) is not int
        or repeats < 1
    ):
        raise ValueError(
            "assign every family to a source lineage and set positive repeats"
        )
    acceptance.metering([], rates)
    module = acceptance.frozen(run, expect_assignment=expect_assignment)
    slot = {} if expect_assignment is None else dict(
        assignment_sha256=autonomous.assignment_digest(expect_assignment)
    )
    return dict(
        **slot,
        id=secrets.token_hex(16),
        protocol=native.PROTOCOL,
        product=product,
        **({"two_layer": True} if two_layer else {}),
        runtime=runtime(),
        views=views,
        images={
            key: native.freeze_image(exports / key, entry["view"])
            for key, entry in views.items()
        },
        lineages=lineages,
        repeats=repeats,
        model=model,
        effort=effort,
        rates=rates,
        providers={
            product: module,
            **{
                arm: provider(arm, path)
                for arm, path in sources.items()
                if path is not None
            },
        },
    )


def binding(plan, number):
    if type(number) is not int or not 1 <= number <= plan["repeats"]:
        raise ValueError("unassigned round")
    return dict(
        study=hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest(),
        round=number,
    )


def study_image(plan, key):
    images = plan.get("images")
    if not isinstance(images, dict) or images.keys() != plan["views"].keys():
        raise ValueError("expected one image per frozen view")
    return native.checked_image_id(images[key])


def admit(root, number, task, arm, source, dest, model, effort):
    plan = acceptance.load(root / "study.json")
    key = f"{task.parent.name}/{task.name}"
    tool = "candidate" if arm == "evidence" else arm
    if (
        arm not in arms(plan)
        or plan["protocol"] != native.PROTOCOL
        or runtime() != plan["runtime"]
        or (model, effort) != (plan["model"], plan["effort"])
        or dest.resolve() != (root / arm / str(number) / key).resolve()
        or key not in plan["views"]
        or fixture(task) != plan["views"][key]["fixture"]
        or (
            tool in (plan["product"], "sess", "obelisk")
            and (not source or provider(tool, source) != plan["providers"].get(tool))
        )
    ):
        raise ValueError("trial does not match frozen study")
    return binding(plan, number), study_image(plan, key)


def difference(scores, control, lineages):
    """Keep paired family-round weights. Drop entire source groups together."""
    delta = {key: int(value) - int(control[key]) for key, value in scores.items()}
    sources = set(lineages.values())
    per_source = {
        s: [d for (f, _), d in delta.items() if lineages[f] == s]
        for s in sorted(sources)
    }
    sensitivity = (
        [
            mean(d for (f, _), d in delta.items() if lineages[f] != source)
            for source in sources
        ]
        if len(sources) > 1
        else []
    )
    counts = Counter(delta.values())
    return dict(
        lift=mean(delta.values()),
        wins=counts[1],
        ties=counts[0],
        losses=counts[-1],
        lineage_lift={s: mean(v) for s, v in per_source.items()},
        leave_one_lineage_out=[min(sensitivity), max(sensitivity)]
        if sensitivity
        else None,
    )


def validate_setup(row):
    setup = row.get("setup_seconds")
    if type(setup) not in (float, int) or not math.isfinite(setup) or setup < 0:
        raise ValueError("missing or invalid setup charge")
    if row["arm"] in ("sess", "obelisk"):
        duration = row.get("provider_setup_seconds")
        if type(duration) not in (int, float) or not 0 <= duration <= setup:
            raise ValueError("invalid native provider setup")
    if row["arm"] != "indexed":
        if "index_build" in row:
            raise ValueError("unexpected index")
        return
    build = row.get("index_build")
    if (
        not isinstance(build, dict)
        or set(build) != {"ok", "ms", "size"}
        or type(build["ok"]) is not bool
        or any(type(build[k]) is not int or build[k] < 0 for k in ("size", "ms"))
        or build["ms"] > setup * 1000 + 1
        or (build["ok"] and not 0 < build["size"] <= 8 * 1024 * 1024)
        or (not build["ok"] and row["interface_ok"])
    ):
        raise ValueError("invalid index build receipt")


def recall_activity(row):
    """Count windows with non-help attempts, without inferring search intent."""
    samples = row.get("recall_samples")
    if samples is None:
        return "unobserved"
    elapsed = row.get("sampling_seconds")
    if type(elapsed) not in (float, int) or not 0 <= elapsed <= row["seconds"]:
        raise ValueError("invalid recall sampling time")
    attempts = row["recall_attempts"]
    calls = row["tool_calls"]
    if (
        not isinstance(samples, list)
        or len(samples) > row["calls"]
        or type(attempts) is not int
        or type(calls) is not int
        or not 0 <= attempts <= calls
    ):
        raise ValueError("invalid recall counts")
    previous = windows = 0
    for count in samples:
        if count is None:
            continue
        if type(count) is not int or not previous <= count <= attempts:
            raise ValueError("invalid recall sample")
        windows += count > previous
        previous = count
    if None in samples or previous != attempts or (not samples and row["calls"]):
        return "incomplete"
    if not attempts:
        return "help_only" if calls else "unused"
    return "multiple_batches" if windows > 1 else "one_batch"


def report(root, plan, exports=None):
    """Absent controls stay unknown. Partial panels cannot yield a point estimate."""
    revision, definition, bm25_sha256 = _runtime_inputs()
    if plan["protocol"] != native.PROTOCOL or plan["runtime"] != revision:
        raise ValueError("score with the frozen protocol and checkout")
    product = plan["product"]
    layers = plan.get("two_layer", False)
    if layers != (exports is not None):
        raise ValueError("supply exports only for a two-layer study")
    if layers:
        entries = list(acceptance.panel(exports))
        if panel_views(exports, entries) != plan["views"]:
            raise ValueError("exports differ from frozen study")
    shared = {}
    expected = {
        root / arm / str(n) / key / "result": (arm, n, key)
        for arm in arms(plan)
        for n in range(1, plan["repeats"] + 1)
        for key in plan["views"]
    }
    acceptance.check_receipt_slots(root, expected)
    results = {}
    scores = {}
    seen = set()
    for arm in arms(plan):
        groups = defaultdict(list)
        trials = []
        retrievals = []
        interrupted = 0
        for path, (lane, n, key) in expected.items():
            if lane != arm:
                continue
            if not path.exists():
                interrupted += any(
                    path.with_name(name).exists() for name in ("attempt", "usage")
                )
                continue
            row = acceptance.load(path)
            if (
                "obelisk_projection" in row
                or "obelisk_skill_revision" in row
                or row["arm"] != arm
                or row["view"] != plan["views"][key]["view"]
                or row.get("image_id") != study_image(plan, key)
                or row["protocol"] != plan["protocol"]
                or row["model"] != plan["model"]
                or row["effort"] != plan["effort"]
                or acceptance.receipt_study(row, n) != binding(plan, n)["study"]
                or (arm == product and row["sha256"] != plan["providers"][arm])
                or (arm == "bm25" and row.get("sha256") != bm25_sha256)
                or (arm in ("sess", "obelisk") and arm not in plan["providers"])
                or (arm in (product, "bm25") and type(row["interface_ok"]) is not bool)
            ):
                raise ValueError("mismatched trial")
            validate_setup(row)
            signature = acceptance.replay_key(row)
            if signature in seen:
                raise ValueError("replayed trial")
            seen.add(signature)
            if layers and arm in ("evidence", product):
                shared[arm, n, key] = row
            if arm == "evidence":
                ids = acceptance.load(exports / key / "tests/key.json")["ids"]
                retrievals.append(
                    acceptance.retrieval(
                        row, plan["views"][key]["view"], plan["providers"][product], ids
                    )
                )
            else:
                groups[key.split("/")[0], n].append(acceptance.outcome(row)[0])
            trials.append((path, row))
        rows = [row for _, row in trials]
        complete = len(rows) == len(plan["views"]) * plan["repeats"]
        results[arm] = dict(
            available=complete,
            observed=len(rows),
            expected=len(plan["views"]) * plan["repeats"],
            outcomes=dict(Counter(map(acceptance.diagnosis, rows))),
            verifier_stages=dict(
                Counter(
                    r["verification"]["stage"] if "verification" in r else "unobserved"
                    for r in rows
                )
            ),
            solver_seconds=sum(r["seconds"] for r in rows),
            setup_seconds=sum(r["setup_seconds"] for r in rows) if rows else None,
            charged_seconds=sum(r["setup_seconds"] + r["seconds"] for r in rows)
            if rows
            else None,
            attempted_without_result=interrupted,
            cost=acceptance.checked_cost(
                acceptance.metering(rows, None if interrupted else plan["rates"]),
                trials,
            )
            if rows
            else None,
            interface_failures=sum(r.get("interface_ok") is False for r in rows),
        )
        if arm in (product, "bm25", "evidence") and rows:
            results[arm]["recall_activity"] = dict(Counter(map(recall_activity, rows)))
            results[arm]["sampling_seconds"] = (
                sum(r["sampling_seconds"] for r in rows)
                if all(r.get("recall_samples") is not None for r in rows)
                else None
            )
        if arm in ("sess", "obelisk") and rows:
            results[arm]["provider_setup_seconds"] = sum(
                r["provider_setup_seconds"] for r in rows
            )
        if arm == "indexed" and rows:
            builds = [r["index_build"] for r in rows]
            results[arm]["index_build"] = dict(
                attempts=len(builds),
                failures=sum(not b["ok"] for b in builds),
                ms=sum(b["ms"] for b in builds),
                bytes=sum(b["size"] for b in builds),
            )
        if arm == "evidence":
            if complete:
                results[arm]["evidence_complete"] = mean(x for x, _ in retrievals)
                results[arm]["evidence_recall"] = mean(x for _, x in retrievals)
            continue
        if complete:
            if any(len(v) != 2 for v in groups.values()):
                raise ValueError("expected two views per family")
            scores[arm] = {k: all(v) for k, v in groups.items()}
            results[arm]["paired_success"] = mean(scores[arm].values())
            passed = sum(scores[arm].values())
            results[arm]["charged_seconds_per_successful_pair"] = (
                results[arm]["charged_seconds"] / passed if passed else None
            )
            results[arm]["pairs"] = [
                dict(family=f, round=n, success=v) for (f, n), v in scores[arm].items()
            ]
    contrasts = {
        arm: difference(scores[product], scores[arm], plan["lineages"])
        if arm in scores and product in scores and product != "augmented"
        else None
        for arm in CONTROLS
    }
    result = dict(
        scope="public_rehearsal",
        study=plan["id"],
        product=product,
        track=TRACKS[product],
        protocol=plan["protocol"],
        rates=plan["rates"],
        lineages=len(set(plan["lineages"].values())),
        repeats=plan["repeats"],
        arms=results,
        candidate_minus_control=contrasts,
    )
    if layers:
        result["two_layer"] = None
        if results[product]["available"] and results["evidence"]["available"]:
            summary = acceptance.combined_rows(
                exports,
                shared,
                plan["providers"][product],
                entries,
                plan["repeats"],
                plan["rates"],
                definition=acceptance.decode(definition),
            )
            # Each attempt is already charged in its arm, including the shared L2.
            del summary["costs"]
            result["two_layer"] = summary
    return result


def main():
    import flash_solver

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--product", choices=TRACKS)
    p.add_argument(
        "--two-layer",
        action="store_true",
        default=None,
        help="Freeze L1 evidence trials alongside the default candidate and L2 controls. Report with --exports.",
    )
    p.add_argument("--freeze", metavar="LINEAGES", type=Path)
    p.add_argument("--exports", type=Path)
    p.add_argument("--run", type=Path)
    p.add_argument("--expect-assignment", help="Builder label from the operator roster")
    p.add_argument("--rounds", type=int)
    p.add_argument("--rates", type=float, nargs=3)
    p.add_argument("--sess", type=Path)
    p.add_argument("--obelisk", type=Path)
    args = p.parse_args()
    file = args.root / "study.json"
    if args.freeze:
        if not args.exports or not args.run or not args.rounds:
            p.error("freeze requires --exports --run --rounds")
        plan = freeze(
            args.exports,
            args.run,
            acceptance.load(args.freeze),
            args.rounds,
            flash_solver.MODEL,
            "high",
            args.rates,
            dict(sess=args.sess, obelisk=args.obelisk),
            product=args.product or "candidate",
            two_layer=bool(args.two_layer),
            expect_assignment=args.expect_assignment,
        )
        args.root.mkdir(mode=0o700, parents=True, exist_ok=False)
        with file.open("x") as stream:
            json.dump(plan, stream, indent=2)
    else:
        if any(
            v is not None for k, v in vars(args).items() if k not in ("root", "exports")
        ):
            p.error("report takes the study root and, for two layers, --exports")
        print(
            json.dumps(report(args.root, acceptance.load(file), args.exports), indent=2)
        )


if __name__ == "__main__":
    main()
