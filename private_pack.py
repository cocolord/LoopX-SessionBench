"""Read a data-only external split. Never import code from the pack."""

import hashlib
import json

import bench


def event_keys(history):
    """Ignore aliases and whitespace when looking for copied episodes."""
    return tuple(
        hashlib.sha256(" ".join(row["text"].split()).encode()).digest()
        for row in history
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


def verify(pack):
    def exact(path, names):
        if (
            path.is_symlink()
            or not path.is_dir()
            or {p.name for p in path.iterdir()} != set(names)
        ):
            raise ValueError("unexpected pack layout")

    if pack.resolve().is_relative_to(bench.ROOT):
        raise ValueError("external pack required")
    exact(pack, ["groups.json", "tasks"])
    digest = hashlib.sha256()

    def bind(path):
        if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o111:
            raise ValueError("expected non-executable regular data")
        digest.update(path.relative_to(pack).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())

    bind(pack / "groups.json")
    assignment = json.loads(
        (pack / "groups.json").read_text(), object_pairs_hook=bench.unique
    )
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

    histories = {}
    for folder in bench.TASKS.iterdir():
        if folder.is_dir():
            _, t, h, _ = bench.load(folder.name)
            if t["family"] in owner:
                raise ValueError("public family")
            histories[event_keys(h)] = t["family"]

    tasks = pack / "tasks"
    if tasks.is_symlink() or not tasks.is_dir():
        raise ValueError("invalid tasks directory")
    seen = set()
    rows = []
    for folder in sorted(tasks.iterdir()):
        exact(folder, bench.FILES)
        for file in sorted(folder.iterdir()):
            bind(file)
        if (bench.TASKS / folder.name).exists():
            raise ValueError("public slug")
        _, t, h, _ = bench.load(folder.name, root=tasks)
        family = t["family"]
        key = event_keys(h)
        if family not in owner or key in histories:
            raise ValueError("unassigned family or reused history")
        if any(
            family != other and single_edit(key, prior)
            for prior, other in histories.items()
        ):
            raise ValueError("single-event variant across families")
        histories[key] = family
        seen.add(family)
        rows.append(
            dict(
                task=folder.name,
                family=family,
                stage=owner[family],
                panel=bench.panel(t),
                dimensions=[d["id"] for d in t["dimensions"]],
            )
        )
    if seen != set(owner):
        raise ValueError("missing evaluation family")
    return rows, digest.hexdigest()
