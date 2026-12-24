"""Read a data-only external split. Never import code from the pack."""

import hashlib
import json

import bench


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

    def signature(h):
        return hashlib.sha256(json.dumps([r["text"] for r in h]).encode()).digest()

    public = set()
    for folder in bench.TASKS.iterdir():
        if folder.is_dir():
            _, t, h, _ = bench.load(folder.name)
            if t["family"] in owner:
                raise ValueError("public family")
            public.add(signature(h))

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
        key = signature(h)
        if family not in owner or key in public:
            raise ValueError("unassigned family or reused history")
        public.add(key)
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
