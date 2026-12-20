"""Offline authoring and retrieval probes for LoopX-SessionBench. No network or models."""

import argparse
import json
import re
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = ROOT / "tasks"
FILES = {"instruction.md", "task.json", "history.jsonl", "judgment.json"}
FIELDS = {"seq", "span", "accept", "reject", "control_text", "control_accept"}
NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
PRIVATE = re.compile(
    r"(?i)(?:/(?:Users|home)/|[a-z]:[\\/]Users[\\/]|https?://|\S+@\S+\.\w+|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY|\b(?:api[_-]?key|password|secret|token)\s*[:=]\s*\S+|"
    r"\b(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{16,})"
)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def record(text, keys):
    obj = json.loads(text, object_pairs_hook=unique)
    require(
        isinstance(obj, dict) and obj.keys() == keys, f"expected fields {sorted(keys)}"
    )
    for key, value in obj.items():
        if key in {"seq", "cutoff"}:
            require(
                type(value) is int and value > 0, f"{key} must be a positive integer"
            )
        else:
            require(isinstance(value, str) and value.strip(), f"fill in {key}")
            require(not PRIVATE.search(value), f"check {key} for private data or URLs")
    return obj


def write(path, obj):
    path.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def location(name):
    require(
        NAME.fullmatch(name) and len(name) <= 64, "use a lowercase slug with hyphens"
    )
    require(not TASKS.is_symlink(), "tasks must be a real directory")
    return TASKS / name


def init(name):
    folder = location(name)
    folder.mkdir(exist_ok=False)
    (folder / "instruction.md").touch()
    write(folder / "task.json", {"family": name, "query": "", "cutoff": 0})
    (folder / "history.jsonl").write_text(
        '{"seq":1,"session":"s01","kind":"request","text":""}\n', encoding="utf-8"
    )
    write(
        folder / "judgment.json", {k: 0 if k == "seq" else "" for k in sorted(FIELDS)}
    )


def load(name):
    folder = location(name)
    require(not folder.is_symlink() and folder.is_dir(), "missing or linked task")
    require(
        {p.name for p in folder.iterdir()} == FILES, "expected exactly four task files"
    )

    def read(file):
        p = folder / file
        require(not p.is_symlink() and p.is_file(), "expected regular files")
        return p.read_text(encoding="utf-8").strip()

    ask = read("instruction.md")
    require(ask and not PRIVATE.search(ask), "missing or sensitive instruction")
    task = record(read("task.json"), {"family", "query", "cutoff"})
    require(NAME.fullmatch(task["family"]), "family must be a slug")
    gold = record(read("judgment.json"), FIELDS)
    history = []
    for i, line in enumerate(read("history.jsonl").splitlines(), 1):
        row = record(line, {"seq", "session", "kind", "text"})
        require(row["seq"] == i, f"expected sequence {i}")
        require(
            row["kind"] in {"request", "note", "tool_result", "handoff"},
            f"bad kind at {i}",
        )
        history.append(row)
    require(len(history) == task["cutoff"], "history must end exactly at cutoff")
    require(len({r["session"] for r in history}) >= 2, "need multiple sessions")
    require(gold["seq"] <= len(history), "evidence beyond cutoff")
    target = history[gold["seq"] - 1]["text"]
    span = gold["span"].casefold()
    query = task["query"].casefold()
    control = gold["control_text"]
    require(
        len(span) >= 10 and gold["span"] in target,
        "mark a verbatim span of 10+ characters",
    )
    require(
        sum(r["text"].casefold().count(span) for r in history) == 1, "ambiguous span"
    )
    require(
        span not in ask.casefold() and span not in control.casefold(), "answer leak"
    )
    require(
        all(query in t.casefold() for t in (ask, target, control)),
        "query missing in a view",
    )
    require(
        any(query in r["text"].casefold() and r["seq"] != gold["seq"] for r in history),
        "add a matching distractor",
    )
    require(
        len(
            {gold[k].strip().casefold() for k in ("accept", "reject", "control_accept")}
        )
        == 3,
        "distinguish the two checks and a wrong turn",
    )
    return ask, task, history, gold


def removed(history, gold):
    return [
        dict(r, text=gold["control_text"]) if r["seq"] == gold["seq"] else r
        for r in history
    ]


def score(history, ids, gold):
    require(
        isinstance(ids, list) and len(ids) <= 5,
        "return a JSON array of up to five sequence IDs",
    )
    require(
        all(type(i) is int and 1 <= i <= len(history) for i in ids),
        "invalid sequence ID",
    )
    require(len(set(ids)) == len(ids), "duplicate sequence ID")
    return any(i == gold["seq"] and gold["span"] in history[i - 1]["text"] for i in ids)


def baseline(history, task):
    q = task["query"].casefold()
    return [r["seq"] for r in reversed(history) if q in r["text"].casefold()]


def check(name):
    _, task, h, j = load(name)
    other = removed(h, j)
    target = [j["seq"]]
    require(
        score(h, target, j) and not score(h, [], j),
        "reference or empty retrieval failed",
    )
    require(not score(other, target, j), "removal still passes")
    ranked = baseline(h, task)
    require(ranked == baseline(other, task), "removal changed literal matches")
    n = sum(r["kind"] == "tool_result" for r in h)
    gap = len(h) - j["seq"]
    result = dict(
        task=name,
        sessions=len({r["session"] for r in h}),
        events=len(h),
        tools=n,
        gap=gap,
        rank=ranked.index(j["seq"]) + 1,
        hit_at_5=score(h, ranked[:5], j),
        tail_20=j["seq"] > len(h) - 20,
        pilot_size=n >= 100 and gap >= 50,
    )
    print(json.dumps(result))


def challenge(name, dest):
    ask, _, h, j = load(name)
    dest.mkdir(parents=True, exist_ok=False, mode=0o700)
    views = ["original", "control"]
    secrets.SystemRandom().shuffle(views)
    key = dict(zip("ab", views))
    for label, role in key.items():
        write(
            dest / f"{label}.json",
            {"instruction": ask, "history": h if role == "original" else removed(h, j)},
        )
    write(dest / "key.json", key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("check").add_argument("task", nargs="?")
    commands.add_parser("init").add_argument("task")
    review = commands.add_parser("challenge")
    review.add_argument("task")
    review.add_argument("output", type=Path)
    evaluate = commands.add_parser("score")
    evaluate.add_argument("task")
    evaluate.add_argument("ids", help="JSON array of ranked sequence IDs")
    args = parser.parse_args()
    try:
        if args.command == "init":
            init(args.task)
        elif args.command == "challenge":
            challenge(args.task, args.output)
        elif args.command == "score":
            _, _, history, gold = load(args.task)
            print(json.dumps({"hit_at_5": score(history, json.loads(args.ids), gold)}))
        else:
            names = (
                [args.task] if args.task else sorted(p.name for p in TASKS.iterdir())
            )
            require(names, "no tasks")
            for name in names:
                check(name)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
