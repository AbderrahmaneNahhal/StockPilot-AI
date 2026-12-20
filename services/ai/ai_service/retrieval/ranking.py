"""Deterministic branch fusion and whole-fragment context packing."""

from fractions import Fraction


def identity(row):
    return row["doc_key"], row["passage_hash"]


def fuse(branches, k):
    representatives, ranks = {}, {}
    for branch, rows in branches.items():
        for position, row in enumerate(rows, 1):
            key = identity(row)
            ranks.setdefault(key, {}).setdefault(branch, position)
            best = representatives.get(key)
            if best is None or (position, row["id"]) < best[:2]:
                representatives[key] = (position, row["id"], row)
    order = sorted(ranks, key=lambda key: (
        -sum(Fraction(1, k + rank) for rank in ranks[key].values()),
        min(ranks[key].values()), representatives[key][1],
    ))
    return [representatives[key][2] for key in order], ranks


def pack(order):
    chosen, skipped, spent = [], {}, 0
    for row in order:
        key = identity(row)
        if any(identity(item) == key for item in chosen):
            continue
        # Canonical interval containment in the same revision and section.
        if any(item["doc_key"] == row["doc_key"] and item["anchor"] == row["anchor"]
               and item["start_offset"] <= row["start_offset"] and item["end_offset"] >= row["end_offset"]
               for item in chosen):
            skipped[key] = "contained"
        elif len(chosen) == 6 or spent + row["tokens"] > 1400:
            skipped[key] = "budget"
        else:
            chosen.append(row)
            spent += row["tokens"]
    return chosen, spent, skipped


def construct(branches, k, policy):
    ordered, ranks = fuse(branches, k)
    leaders = {branch: rows[0] for branch, rows in branches.items() if rows}
    reserved = set()
    if policy == "limited":
        reserved = {identity(row) for row in leaders.values()}
    elif policy == "adaptive":
        baseline, _, _ = pack(ordered)
        represented = {branch for row in baseline[:3] for branch in ranks[identity(row)]}
        missing = next((branch for branch in leaders if branch not in represented), None)
        if missing is not None:
            reserved.add(identity(leaders[missing]))
    chosen, spent, skipped = pack(sorted(ordered, key=lambda row: identity(row) not in reserved))
    champions = {}
    for branch, leader in leaders.items():
        key = identity(leader)
        equivalent = next((row for row in chosen if identity(row) == key), None)
        if equivalent:
            champions[branch] = "exact" if equivalent["id"] == leader["id"] else "equivalent"
        else:
            champions[branch] = skipped.get(key, "rank")
    return chosen, spent, champions
