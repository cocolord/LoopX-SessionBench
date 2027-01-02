"""Read a data-only external split. Never import code from the pack."""

from dataclasses import dataclass
import hashlib
import json
import re
from pathlib import Path

import bench


def collapse_whitespace(text):
    return " ".join(text.split())


def event_key(text):
    return hashlib.sha256(collapse_whitespace(text).encode()).digest()


def event_keys(history):
    """Ignore aliases and whitespace when looking for copied episodes."""
    return tuple(event_key(row["text"]) for row in history)


def episode_keys(history):
    """Compare complete streams under two common event boundary conventions."""
    texts = [row["text"] for row in history]
    # A log chunk can end inside a sentence. A line exporter can drop the
    # separator between two words. Compare like with like in each projection.
    return (
        hashlib.sha256("".join(texts).encode()).digest(),
        hashlib.sha256(collapse_whitespace(" ".join(texts)).encode()).digest(),
    )


def single_edit(a, b):
    """One event differs and at least two distinct events still match in order."""
    if len(a) > len(b):
        a, b = b, a
    if len(b) - len(a) > 1:
        return False
    i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), len(a))
    if len(a) == len(b):
        if i == len(a) or a[i + 1 :] != b[i + 1 :]:
            return False
        shared = a[:i] + a[i + 1 :]
    else:
        if a[i:] != b[i + 1 :]:
            return False
        shared = a
    return len(set(shared)) >= 2


def source_aliases(ids, *, allow_empty=False):
    if (
        not isinstance(ids, list)
        or (not ids and not allow_empty)
        or not all(
            isinstance(x, str) and re.fullmatch(r"s-[1-9][0-9]*", x) for x in ids
        )
        or len(ids) != len(set(ids))
    ):
        raise ValueError("invalid source aliases")
    return ids


def check_lineage(data, public_tasks, rows):
    """Check the operator's declarations without exporting the source map."""
    doc = json.loads(data, object_pairs_hook=bench.unique)
    if not isinstance(doc, dict) or set(doc) != {"public", "external", "retired"}:
        raise ValueError("invalid lineage manifest")
    external = {r["task"]: r["family"] for r in rows}
    for key, tasks in (("public", public_tasks), ("external", external)):
        if not isinstance(doc[key], dict) or set(doc[key]) != set(tasks):
            raise ValueError("lineage must cover exactly the current tasks")

    exposed = set(source_aliases(doc["retired"], allow_empty=True))
    for ids in doc["public"].values():
        exposed.update(source_aliases(ids))
    families = {}
    for task, family in external.items():
        for source in source_aliases(doc["external"][task]):
            if source in exposed or families.setdefault(source, family) != family:
                raise ValueError("source reused outside its external family")


@dataclass(frozen=True)
class Release:
    """Operator-only hashes for streaming one verified release task by task."""

    root: Path
    rows: list[dict]
    digest: str
    hashes: dict[str, dict[str, bytes]]

    def load(self, task):
        return bench.load(task, root=self.root, expected_hashes=self.hashes[task])


def verify(pack):
    release = inspect_pack(pack)
    return release.rows, release.digest


def inspect_pack(pack):
    def exact(path, names):
        if (
            path.is_symlink()
            or not path.is_dir()
            or {p.name for p in path.iterdir()} != set(names)
        ):
            raise ValueError("unexpected pack layout")

    if pack.resolve().is_relative_to(bench.ROOT):
        raise ValueError("external pack required")
    lineage = pack / "lineage.json"
    declared = lineage.exists() or lineage.is_symlink()
    exact(pack, ["groups.json", "tasks"] + (["lineage.json"] if declared else []))
    digest = hashlib.sha256()

    def bind(path, hashes=None):
        if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o111:
            raise ValueError("expected non-executable regular data")
        digest.update(path.relative_to(pack).as_posix().encode() + b"\0")
        data = path.read_bytes()
        key = hashlib.sha256(data).digest()
        digest.update(key)
        if hashes is not None:
            hashes[path.name] = key
        return data

    assignment = json.loads(bind(pack / "groups.json"), object_pairs_hook=bench.unique)
    if not isinstance(assignment, dict) or set(assignment) != {"checkpoint", "final"}:
        raise ValueError("both evaluation stages required")
    owner = {}
    for stage, families in assignment.items():
        if not isinstance(families, list) or not families:
            raise ValueError("empty evaluation stage")
        for family in families:
            if (
                not isinstance(family, str)
                or not bench.NAME.fullmatch(family)
                or family in owner
            ):
                raise ValueError("invalid or repeated family")
            owner[family] = stage

    public_tasks = set()
    histories = {}
    episodes = {}
    public_labels = set()
    evidence_families = {}

    def required(key, gold):
        # A text lookup can recover all required IDs even after a reorder.
        return frozenset(key[mark["seq"] - 1] for mark in bench.evidence(gold))

    for folder in bench.TASKS.iterdir():
        if folder.is_dir():
            public_tasks.add(folder.name)
            _, t, h, gold = bench.load(folder.name)
            if t["family"] in owner:
                raise ValueError("public family")
            key = event_keys(h)
            histories[key] = t["family"]
            for projection in enumerate(episode_keys(h)):
                episodes[projection] = t["family"]
            public_labels.update(required(key, gold))
            # Each released single-event control also labels a searchable record.
            public_labels.update(
                event_key(mark["control_text"]) for mark in bench.evidence(gold)
            )

    tasks = pack / "tasks"
    if tasks.is_symlink() or not tasks.is_dir():
        raise ValueError("invalid tasks directory")
    seen = set()
    rows = []
    hashes = {}
    for folder in sorted(tasks.iterdir()):
        exact(folder, bench.FILES)
        expected = hashes[folder.name] = {}
        for file in sorted(folder.iterdir()):
            bind(file, expected)
        if (bench.TASKS / folder.name).exists():
            raise ValueError("public slug")
        _, t, h, gold = bench.load(folder.name, root=tasks, expected_hashes=expected)
        family = t["family"]
        key = event_keys(h)
        if family not in owner or key in histories:
            raise ValueError("unassigned family or reused history")
        if any(
            family != other and single_edit(key, prior)
            for prior, other in histories.items()
        ):
            raise ValueError("single-event variant across families")
        for projection in enumerate(episode_keys(h)):
            if episodes.setdefault(projection, family) != family:
                raise ValueError("resegmented history across families")
        chain = required(key, gold)
        # A solver can pool public labels without knowing which task supplied each.
        # Checkpoint labels are private, so compare external chains separately.
        if len(chain) >= 2 and (
            chain <= public_labels
            or evidence_families.setdefault(chain, family) != family
        ):
            raise ValueError("reused evidence across families")
        histories[key] = family
        seen.add(family)
        rows.append(
            dict(
                task=folder.name,
                family=family,
                stage=owner[family],
                source_check="declared_disjoint" if declared else "unrecorded",
                panel=bench.panel(t),
                dimensions=[d["id"] for d in t["dimensions"]],
            )
        )
    if seen != set(owner):
        raise ValueError("missing evaluation family")
    if declared:
        check_lineage(bind(lineage), public_tasks, rows)
    return Release(tasks, rows, digest.hexdigest(), hashes)
