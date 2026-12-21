"""Offline authoring and retrieval probes for LoopX-SessionBench. No network or models."""

import argparse
import json
import re
import secrets
from collections import Counter
from math import log
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TASKS = ROOT / "tasks"
FILES = {"instruction.md", "task.json", "history.jsonl", "judgment.json"}
DIMENSIONS = {
    "scope-binding",
    "provenance",
    "experiment-validity",
    "retry-policy",
    "supersession",
    "causal-diagnosis",
}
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
        if key == "dimensions":
            require(isinstance(value, list) and value, "provide a primary dimension")
            seen = set()
            for item in value:
                require(
                    isinstance(item, dict) and item.keys() == {"id", "criterion"},
                    "expected id and criterion",
                )
                label, test = item["id"], item["criterion"]
                require(
                    isinstance(label, str) and label in DIMENSIONS - seen,
                    "unknown or repeated dimension",
                )
                require(
                    isinstance(test, str) and test.strip() and not PRIVATE.search(test),
                    "supply a public criterion",
                )
                seen.add(label)
        elif key in {"seq", "cutoff"}:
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
    write(
        folder / "task.json",
        {
            "family": name,
            "query": "",
            "cutoff": 0,
            "dimensions": [{"id": "", "criterion": ""}],
        },
    )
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
    task = record(read("task.json"), {"family", "query", "cutoff", "dimensions"})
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


def tool_length_ranks(history, targets):
    """One-based positions among tool results, shortest first, then sequence ID."""
    tools = sorted(
        (len(row["text"]), row["seq"])
        for row in history
        if row["kind"] == "tool_result"
    )
    ranks = {seq: rank for rank, (_, seq) in enumerate(tools, 1)}
    return [ranks.get(seq) for seq in targets]


def longest_tool_ranks(history, marks):
    """Rank each marked row against unchanged peers in its own contrast."""
    tools = {
        row["seq"]: (len(row["text"]), len(row["text"].split()))
        for row in history
        if row["kind"] == "tool_result"
    }

    def rank(seq, size, field):
        # Earlier sequence IDs win ties in either direction.
        return 1 + sum(
            other != seq and (-lengths[field], other) < (-size, seq)
            for other, lengths in tools.items()
        )

    result = []
    for mark in marks:
        seq = mark["seq"]
        if seq not in tools:
            result.append(None)
            continue
        chars, words = tools[seq]
        replacement = mark["control_text"]
        result.append(
            dict(
                chars=rank(seq, chars, 0),
                control_chars=rank(seq, len(replacement), 0),
                words=rank(seq, words, 1),
                control_words=rank(seq, len(replacement.split()), 1),
            )
        )
    return result


def word_5grams(history):
    """Count overlapping windows across records, keeping numbers and ignoring case."""
    words = re.findall(r"\w+", " ".join(row["text"] for row in history).casefold())
    total = max(0, len(words) - 4)
    distinct = len({tuple(words[i : i + 5]) for i in range(total)})
    return {"total": total, "distinct": distinct}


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
    later_matches = ranked.index(j["seq"])
    gap = len(h) - j["seq"]
    result = dict(
        task=name,
        sessions=len({r["session"] for r in h}),
        events=len(h),
        tools=n,
        gap=gap,
        text_chars=sum(len(r["text"]) for r in h),
        chars_after=sum(len(r["text"]) for r in h[j["seq"] :]),
        tools_after=sum(r["kind"] == "tool_result" for r in h[j["seq"] :]),
        tool_length_ranks=tool_length_ranks(h, target),
        word_5grams=word_5grams(h),
        longest_tool_ranks=longest_tool_ranks(h, [j, *j.get("links", [])]),
        earlier_matches=len(ranked) - later_matches - 1,
        later_matches=later_matches,
        windows={k: gap < k for k in (20, 100, 500, 1000)},
        rank=later_matches + 1,
        hit_at_5=score(h, ranked[:5], j),
        tail_20=j["seq"] > len(h) - 20,
        pilot_size=n >= 100 and gap >= 50,
    )
    print(json.dumps(result))


def coverage(tasks):
    counts = Counter()
    primary = Counter()
    for task in tasks:
        tags = [item["id"] for item in task["dimensions"]]
        primary[tags[0]] += 1
        counts.update(tags)
    return dict(
        tasks=len(tasks),
        families=len({t["family"] for t in tasks}),
        dimensions={
            k: dict(primary=primary[k], any_role=counts[k]) for k in sorted(DIMENSIONS)
        },
    )


def bm25(history, query):
    def tokens(text):
        return re.findall(r"\w+", text.casefold())

    terms = sorted(set(tokens(query)))
    docs = [Counter(tokens(row["text"])) for row in history]
    avg = sum(d.total() for d in docs) / len(docs) or 1
    weights = {}
    for term in terms:
        df = sum(term in d for d in docs)
        weights[term] = log(1 + (len(docs) - df + 0.5) / (df + 0.5))
    scores = []
    for row, d in zip(history, docs, strict=True):
        norm = 1.2 * (0.25 + 0.75 * d.total() / avg)
        value = sum(weights[t] * 2.2 * d[t] / (d[t] + norm) for t in terms if t in d)
        if value:
            scores.append((value, row["seq"]))
    return [seq for _, seq in sorted(scores, reverse=True)[:5]]


def compare(names, obelisk=None):
    results = {}
    for name in names:
        ask, task, h, gold = load(name)
        rankings = {
            "recent": [r["seq"] for r in h[-5:][::-1]],
            "literal": baseline(h, task)[:5],
            "bm25": bm25(h, task["query"]),
            "bm25_instruction": bm25(h, ask),
        }
        if obelisk:
            from obelisk_baseline import search

            rankings["obelisk_0.5.0"] = search(obelisk, h, task["query"])
        results[name] = {
            k: ids.index(gold["seq"]) + 1 if score(h, ids, gold) else None
            for k, ids in rankings.items()
        }
    totals = {}
    for method in results[names[0]]:
        ranks = [r[method] for r in results.values() if r[method]]
        totals[method] = dict(
            hits=len(ranks),
            n=len(names),
            hit_at_5=len(ranks) / len(names),
            mrr_at_5=sum(1 / r for r in ranks) / len(names),
        )
    return dict(rank_at_5=results, summary=totals)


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
    commands.add_parser("coverage")
    trial = commands.add_parser("compare")
    trial.add_argument("task", nargs="?")
    trial.add_argument(
        "--obelisk", type=Path, help="trusted Obelisk CLI 0.5.0 executable"
    )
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
                [args.task]
                if getattr(args, "task", None)
                else sorted(p.name for p in TASKS.iterdir())
            )
            require(names, "no tasks")
            if args.command == "coverage":
                print(json.dumps(coverage([load(n)[1] for n in names]), indent=2))
            elif args.command == "compare":
                print(json.dumps(compare(names, args.obelisk), indent=2))
            else:
                for name in names:
                    check(name)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
