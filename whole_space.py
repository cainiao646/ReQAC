"""Enumerate legal base-reference publications and evaluate the full truth tables."""

from collections import Counter
from functools import reduce
from itertools import combinations, product
from operator import or_


def yes(mask, facts):
    return (mask & facts) == mask


def subset(left, right):
    return all(a & ~b == 0 for a, b in zip(left, right))


def difference_count(left, right):
    return sum((a & ~b).bit_count() for a, b in zip(left, right))


def observation_profiles(roster, view):
    if view == "own":
        return [(profile,) for profile in roster]
    return [(profile, roster[(i + 1) % len(roster)]) for i, profile in enumerate(roster)]


def evaluate_case(case, archive, view, requests, outcomes, oracle):
    key = case["case"], archive, view
    base = case["menu"]
    roster = case["roster"]
    width = case["width"]
    assert len(base) == 4 and width == 6 and len(roster) == 8
    profiles = range(1 << width)
    observations = observation_profiles(roster, view)

    def signature(mask, observed):
        return tuple(yes(mask, profile) for profile in observed)

    def ties(menu, observed):
        return [
            (i, j) for i, j in combinations(range(len(menu)), 2)
            if signature(menu[i], observed) == signature(menu[j], observed)
        ]

    tied_pairs = [ties(base, observed) for observed in observations]
    structural = all(
        sum(size >= 2 for size in Counter(signature(mask, observed) for mask in base).values()) <= 1
        for observed in observations
    )
    truth_sets = [sum(1 << profile for profile in profiles if yes(mask, profile)) for mask in profiles]

    def agree(masks, pairs, admitted):
        for i, j in pairs:
            admitted &= ~(truth_sets[masks[i]] ^ truth_sets[masks[j]])
        return admitted

    old = case["old"]
    prior = [
        truth_sets[0] if archive == "empty" else agree(old, ties(old, observed), truth_sets[0])
        for observed in observations
    ]

    def admissions(masks):
        return tuple(agree(masks, pairs, admitted) for pairs, admitted in zip(tied_pairs, prior))

    base_admissions = admissions(base)
    decision_space = [
        [
            mask for mask in profiles
            if yes(base_mask, mask) and all(yes(mask, profile) == yes(base_mask, profile) for profile in roster)
        ]
        for base_mask in base
    ]
    legal = {}
    examined = 0
    for masks in product(*decision_space):
        examined += 1
        admitted = admissions(masks)
        if subset(base_admissions, admitted) and all(bits >> profile & 1 for bits, profile in zip(admitted, roster)):
            legal[masks] = admitted
    assert len(legal) == int(oracle[key]["base_legal_assignments"]), key
    assert examined == int(oracle[key]["oracle_assignments"]), key

    greatest = tuple(reduce(or_, masks) for masks in zip(*legal))
    greatest_admissions = legal[greatest]
    attainable_union = tuple(reduce(or_, sets) for sets in zip(*legal.values()))
    joint_union = attainable_union in legal.values()

    # E_h adds U_i -> x_j to the prior constraints for each ordered tied pair.
    envelope = prior.copy()
    for h, pairs in enumerate(tied_pairs):
        for i, j in pairs:
            envelope[h] &= ~(
                (truth_sets[greatest[i]] & ~truth_sets[base[j]]) |
                (truth_sets[greatest[j]] & ~truth_sets[base[i]])
            )
    assert subset(greatest_admissions, attainable_union) and subset(attainable_union, envelope), key
    certified = tuple(envelope) == greatest_admissions
    assert not structural or certified, key
    assert not certified or joint_union, key

    def published(method):
        return tuple(map(int, outcomes[(*key, method)]["masks"].split()))

    assert greatest == published("greatest") == published("two_checked"), key
    fallback_admissions = legal[published("checked_fallback")]

    def score(admitted):
        return sum(admitted[h] >> profile & 1 for h, profile in requests)

    optimum = max(map(score, legal.values()))
    scheduled_union = score(attainable_union)
    assert optimum == int(oracle[key]["oracle_optimum"]) == scheduled_union, key
    assert score(legal[published("bounded_exact")]) == score(legal[published("scan_repair")]) == optimum, key
    return dict(
        case=key[0], archive=archive, view=view, examined=examined, feasible=len(legal),
        structural=int(structural), certified=int(certified), beyond_simple=int(not structural and certified),
        all_achievable_by_U=int(greatest_admissions == attainable_union),
        union_possible=int(joint_union), conflict=int(not joint_union),
        other_mask_needed=int(joint_union and greatest_admissions != attainable_union),
        inconclusive_but_U_complete=int(not certified and greatest_admissions == attainable_union),
        full_extra_U_vs_fallback=difference_count(greatest_admissions, fallback_admissions),
        full_lost_U_vs_fallback=difference_count(fallback_admissions, greatest_admissions),
        strictly_more_on_pass=int(certified and greatest_admissions != fallback_admissions),
        U_misses=difference_count(attainable_union, greatest_admissions),
        scheduled_opt=optimum, scheduled_U=score(greatest_admissions),
        scheduled_conflicts=int(optimum < scheduled_union),
    )


def summarize(audit, fresh_count):
    def aggregate(rows):
        fields = list(rows[0])[3:]
        return dict(n=len(rows), **{field: sum(row[field] for row in rows) for field in fields})

    summary = {
        f"{archive}-{view}": aggregate([row for row in audit if (row["archive"], row["view"]) == (archive, view)])
        for archive in ("empty", "prior") for view in ("own", "linked")
    }
    summary["all"] = aggregate(audit)
    summary["unique_conflict_rosters"] = sorted({row["case"] for row in audit if row["conflict"]})
    summary["unique_inconclusive_rosters"] = sorted({row["case"] for row in audit if not row["certified"]})
    summary["fully_certified_rosters"] = fresh_count - len(summary["unique_inconclusive_rosters"])
    counts = summary["all"]
    assert tuple(counts[field] for field in (
        "n", "structural", "beyond_simple", "inconclusive_but_U_complete",
        "other_mask_needed", "conflict", "strictly_more_on_pass",
    )) == (768, 228, 524, 1, 3, 12, 356)
    return summary
