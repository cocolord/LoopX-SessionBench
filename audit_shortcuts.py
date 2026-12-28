"""Author-side probes of position, formatting and instruction terms."""

import argparse
from collections import Counter
import json
from pathlib import Path
import re

import bench
from metrics import shortcut_rankings


def json_container(text):
    """Recognize whole tool records without inspecting keys or matching a task."""
    if not text.lstrip().startswith(("{", "[")):
        return False
    try:
        return isinstance(json.loads(text), (dict, list))
    except (ValueError, RecursionError):
        return False


def select(prefix, budget):
    positions = shortcut_rankings(prefix, budget)
    center = len(prefix) // 2
    # Grow the centered window one event at a time, starting on the left.
    positions["middle"] = []
    for i in range(min(len(prefix), budget)):
        offset = i // 2 if i % 2 == 0 else -(i // 2 + 1)
        positions["middle"].append(prefix[center + offset]["seq"])
    tools = [r for r in prefix if r["kind"] == "tool_result"]
    positions["first_tools"] = [r["seq"] for r in tools[:budget]]
    positions["last_tools"] = [r["seq"] for r in reversed(tools[-budget:])]
    # A short stream of machine receipts can stand out among source excerpts.
    records = [r["seq"] for r in tools if json_container(r["text"])]
    positions["json_containers"] = records[:budget]
    positions["recent_json_containers"] = records[::-1][:budget]
    counts = Counter(r["text"][:8] for r in tools)
    rare = sorted(tools, key=lambda r: counts[r["text"][:8]])
    positions["rare_prefix"] = [r["seq"] for r in rare[:budget]]
    return positions


def thresholds(rankings, needed):
    """Smallest extra budget exposing every required slot for each selector."""
    hits = {}
    for key, ids in rankings.items():
        ranks = {seq: rank for rank, seq in enumerate(ids, 1) if seq in needed}
        if ranks and len(ranks) == len(needed):
            hits[key] = max(ranks.values())
    return hits


def audit(history, gold, *, budget=5, tail=0, sweep=False):
    """Compare slot availability, including the replacement at the same position."""
    bench.require(type(budget) is int and budget > 0, "expected a positive budget")
    bench.require(type(tail) is int and tail >= 0, "expected a nonnegative tail")
    end = max(0, len(history) - tail)
    marks = bench.evidence(gold)
    needed = {m["seq"] for m in marks if m["seq"] <= end}
    original = select(history[:end], budget)
    covered = thresholds(original, needed)
    stable = dict(covered)
    controls = []
    for hop, mark in enumerate(marks, 1):
        target = mark["seq"]
        changed = (
            original
            if target > end
            else select(bench.removed(history[:end], mark), budget)
        )
        hits = thresholds(changed, needed)
        stable = {k: max(stable[k], hits[k]) for k in stable if k in hits}
        control = dict(
            hop=hop,
            in_tail=target > end,
            control_complete=list(hits),
            gained=[
                key
                for key, ids in changed.items()
                if target in ids and target not in original[key]
            ],
            lost=[
                key
                for key, ids in changed.items()
                if target not in ids and target in original[key]
            ],
        )
        if sweep:
            control["first_budget"] = hits
        controls.append(control)
    result = dict(
        budget=budget,
        tail_events=len(history) - end,
        tail_only=not needed,
        required=len(marks),
        original_complete=list(covered),
        controls=controls,
    )
    if sweep:
        result.update(original_first_budget=covered, all_views_first_budget=stable)
    return result


def filter_costs(history, gold, *, starts_with=None, encode=None):
    """Count a fixed unbounded filter on the original and each replacement."""
    if starts_with is not None:
        bench.require(starts_with.strip(), "expected a nonblank prefix")
    marks = bench.evidence(gold)
    needed = {mark["seq"] for mark in marks}

    def matches(row):
        if starts_with is not None:
            return row["text"].startswith(starts_with)
        return row["kind"] == "tool_result" and json_container(row["text"])

    def measure(row):
        size = len(row["text"].encode("utf-8"))
        cost = Counter(events=1, text_bytes=size)
        if encode is not None:
            cost["tokens"] = len(encode(row["text"]))
        return cost

    def summary(full, kept, hits):
        return dict(
            scanned=dict(full),
            retained=dict(kept),
            covered=hits,
            complete=hits == len(needed),
        )

    full = Counter(events=0, text_bytes=0)
    if encode is not None:
        full["tokens"] = 0
    kept = full.copy()
    slots = {}
    for row in history:
        cost = measure(row)
        selected = matches(row)
        full.update(cost)
        if selected:
            kept.update(cost)
        if row["seq"] in needed:
            slots[row["seq"]] = row, selected, cost
    bench.require(slots.keys() == needed, "missing evidence position")
    hits = sum(selected for _, selected, _ in slots.values())
    controls = []
    for mark in marks:
        row, selected, cost = slots[mark["seq"]]
        replacement = dict(row, text=mark["control_text"])
        included = matches(replacement)
        new_cost = measure(replacement)
        # The predicate sees one event at a time. Only that slot can change.
        scan, subset = full.copy(), kept.copy()
        scan.subtract(cost)
        scan.update(new_cost)
        if selected:
            subset.subtract(cost)
        if included:
            subset.update(new_cost)
        controls.append(summary(scan, subset, hits - selected + included))
    return dict(
        selector="starts_with" if starts_with is not None else "json_containers",
        required=len(needed),
        original=summary(full, kept, hits),
        controls=controls,
    )


# One bounded follow-up from a repeated identifier. Never emit the identifier.
IDENTIFIER = re.compile(r"\b[A-Za-z][A-Za-z0-9]*_[A-Za-z0-9_]+\b", re.ASCII)


def session_lookup(history, gold):
    """Compare a short session and an equal-length tail, before and after edits."""
    marks = bench.evidence(gold)
    needed = {m["seq"] for m in marks}
    counts = Counter(row["session"] for row in history)
    size = min(counts.values())
    if list(counts.values()).count(size) != 1:
        return dict(applicable=False, reason="tied_shortest")
    if size > 20:
        return dict(applicable=False, reason="over_limit")

    def measure(rows, seed):
        seen = Counter()
        for row in seed:
            seen.update(set(IDENTIFIER.findall(row["text"])))
        key = min(
            (word for word, n in seen.items() if n >= 2),
            key=lambda word: (-len(word), word),
            default=None,
        )
        held = {row["seq"] for row in seed}
        extra = []
        inspected = len(seed)
        if key is not None:
            for row in rows:
                if row["seq"] in held:
                    continue
                inspected += 1
                if key in IDENTIFIER.findall(row["text"]):
                    extra.append(row)
                    if len(extra) == 20:
                        break
        kept = seed + extra
        covered = len(needed.intersection(row["seq"] for row in kept))
        return dict(
            seed_covered=len(needed & held),
            lookup=key is not None,
            inspected=inspected,
            retained=len(kept),
            text_bytes=sum(len(row["text"].encode()) for row in kept),
            covered=covered,
            complete=covered == len(needed),
        )

    def compare(rows):
        short = [row for row in rows if counts[row["session"]] == size]
        return dict(short=measure(rows, short), tail=measure(rows, rows[-size:]))

    return dict(
        applicable=True,
        seed_events=size,
        required=len(needed),
        original=compare(history),
        controls=[compare(bench.removed(history, m)) for m in marks],
    )


def instruction_terms(instruction, history, gold, budget):
    """Can one unchanged word reach every marked position in every view?"""
    bench.require(type(budget) is int and budget > 0, "expected a positive budget")
    marks = bench.evidence(gold)
    needed = {m["seq"] for m in marks}
    terms = {
        word
        for word in re.findall(r"\w+", instruction.casefold())
        if len(word) >= 4 and any(c.isalpha() for c in word)
    }
    # Both rankings require the term to occur in each returned event. Avoid
    # rescanning a long archive for words absent from any original mark.
    possible = terms.copy()
    for row in history:
        if row["seq"] in needed:
            text = row["text"].casefold()
            possible = {word for word in possible if word in text}

    def measure(rank):
        def depths(rows, words):
            return thresholds({word: rank(rows, word) for word in words}, needed)

        original = depths(history, sorted(possible))
        stable = original
        for mark in marks:
            if not stable:
                break
            hits = depths(bench.removed(history, mark), stable)
            stable = {key: max(stable[key], depth) for key, depth in hits.items()}
        return dict(
            original_terms=len(original),
            all_views_terms=len(stable),
            min_all_views_budget=min(stable.values(), default=None),
        )

    return dict(
        candidates=len(terms),
        literal=measure(lambda h, q: bench.baseline(h, {"query": q})[:budget]),
        bm25=measure(lambda h, q: bench.bm25(h, q, limit=budget)),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", nargs="?")
    parser.add_argument("--tasks-root", type=Path, default=bench.TASKS)
    parser.add_argument("--budget", type=int, default=5)
    parser.add_argument("--tail-events", type=int, default=0)
    parser.add_argument(
        "--sweep",
        action="store_true",
        help="report first full coverage for each selector through --budget",
    )
    parser.add_argument(
        "--filter-costs",
        action="store_true",
        help="also measure a separate full-history JSON tool filter without a cap",
    )
    parser.add_argument(
        "--starts-with",
        help="use a literal text prefix on all kinds for --filter-costs",
    )
    parser.add_argument(
        "--tokens", action="store_true", help="add o200k_base counts to --filter-costs"
    )
    parser.add_argument(
        "--session-lookup",
        action="store_true",
        help="compare one identifier lookup from the shortest session and the tail",
    )
    parser.add_argument(
        "--instruction-terms",
        action="store_true",
        help="check single words from the instruction on the full history at --budget",
    )
    args = parser.parse_args()
    if (args.starts_with is not None or args.tokens) and not args.filter_costs:
        parser.error("--starts-with and --tokens require --filter-costs")
    encode = None
    if args.tokens:
        try:
            import tiktoken
        except ImportError:
            parser.error("install tiktoken==0.12.0 for --tokens")
        encode = tiktoken.get_encoding("o200k_base").encode_ordinary
    try:
        root = args.tasks_root
        bench.require(
            root.is_dir() and not root.is_symlink(), "expected a tasks directory"
        )
        names = [args.task] if args.task else sorted(p.name for p in root.iterdir())
        bench.require(names, "no tasks")
        for name in names:
            instruction, task, history, gold = bench.load(name, root=root)
            result = audit(
                history,
                gold,
                budget=args.budget,
                tail=args.tail_events,
                sweep=args.sweep,
            )
            if args.instruction_terms:
                result["instruction_terms"] = instruction_terms(
                    instruction, history, gold, args.budget
                )
            if args.session_lookup:
                result["session_lookup"] = session_lookup(history, gold)
            if args.filter_costs:
                result["full_history_filter"] = filter_costs(
                    history, gold, starts_with=args.starts_with, encode=encode
                )
                if args.tokens:
                    result["full_history_filter"]["tokenizer"] = "o200k_base"
            if args.sweep:
                result["family"] = task["family"]
            print(json.dumps(dict(task=name, panel=bench.panel(task), **result)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
