"""Verify selected evaluation results using only the files beside this script."""

import csv
import json
from functools import reduce
from itertools import combinations, product
from operator import or_
from pathlib import Path


HERE = Path(__file__).resolve().parent
METHODS = ("guard", "two_rounds", "full_synthesis")
OPERATIONS = ("setups", "extra_issues", "publications")
MENUS = ((0, 1), (0, 1, 2), (0, 1, 2, 14))
CUBE = range(128)
HOLDERS = range(6)
TRUTH = tuple(sum(1 << x for x in CUBE if x & mask == mask) for mask in CUBE)
ALL_PROFILES = TRUTH[0]
ALL_HOLDERS = sum(1 << (len(CUBE) * h) for h in HOLDERS)
ALL_CASES = ALL_PROFILES * ALL_HOLDERS


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(actual, expected, label):
    require(actual == expected, f"{label}: got {actual!r}, expected {expected!r}")


def read_rows(name, columns):
    with (HERE / name).open(encoding="utf-8", newline="") as handle:
        records = csv.DictReader(handle)
        check(records.fieldnames, list(columns), f"{name} columns")
        for row in records:
            require(None not in row and all(value not in (None, "") for value in row.values()),
                    f"Incomplete record in {name} at line {records.line_num}")
            yield row


def fixed_histories():
    counts = {"scheduled": 0, **dict.fromkeys(METHODS, 0)}
    publications = three_candidates = three_candidate_conflicts = 0
    columns = ("publication", "candidates", "joint_conflict", *counts)
    for expected_id, row in enumerate(read_rows("fixed_publications.csv", columns), 1):
        publication, candidates, conflict, scheduled, guard, two, full = map(int, row.values())
        check(publication, expected_id, "Fixed publication ID")
        require(candidates in (3, 4) and conflict in (0, 1), f"Invalid publication {publication}")
        require(0 <= guard <= two == full <= scheduled, f"Invalid admissions at {publication}")
        for field in counts:
            counts[field] += int(row[field])
        publications += 1
        if candidates == 3:
            three_candidates += 1
            three_candidate_conflicts += conflict

    check(publications, 869, "Fixed publications")
    check(counts, dict(scheduled=648, guard=454, two_rounds=471, full_synthesis=471),
          "Fixed-history admissions")
    check((three_candidates, three_candidate_conflicts), (226, 0), "Three-candidate cases")
    return dict(publications=publications, **counts, three_candidates=three_candidates,
                three_candidate_conflicts=three_candidate_conflicts)


def actions_workload():
    workload = {}
    profile_fields = tuple(f"profile_{holder + 1}" for holder in HOLDERS)
    columns = ("history", "epoch", *profile_fields, "scheduled_mask")
    for row in read_rows("actions_workload.csv", columns):
        history, epoch = int(row["history"]), int(row["epoch"])
        profiles = tuple(int(row[field]) for field in profile_fields)
        scheduled = int(row["scheduled_mask"])
        key = (history, epoch)
        require(key not in workload and 0 <= scheduled < 1 << len(HOLDERS)
                and all(profile in CUBE for profile in profiles), f"Invalid workload record {key}")
        workload[key] = profiles, scheduled

    check(set(workload), set(product(range(1, 49), range(3))), "Workload coverage")
    for history in range(1, 49):
        check(workload[history, 0][1], (1 << len(HOLDERS)) - 1, "Initial enrollment")
        for epoch in (1, 2):
            profiles, scheduled = workload[history, epoch]
            previous, _ = workload[history, epoch - 1]
            require(all(profiles[h] == previous[h] for h in HOLDERS if not scheduled >> h & 1),
                    f"Unscheduled profile change at history {history}, epoch {epoch}")
    return workload


def rolling_actions(workload):
    totals = {method: dict.fromkeys(("scheduled", "admitted", "retained", *OPERATIONS), 0)
              for method in METHODS}
    seen = set()
    columns = ("history", "epoch", "method", "admitted", "retained", *OPERATIONS)
    for row in read_rows("actions_rolling.csv", columns):
        history, epoch, method = int(row["history"]), int(row["epoch"]), row["method"]
        key = (history, epoch, method)
        require(key not in seen and (history, epoch) in workload and epoch in (1, 2)
                and method in totals, f"Invalid rolling record {key}")
        seen.add(key)
        scheduled = workload[history, epoch][1].bit_count()
        counts = {field: int(row[field]) for field in columns[3:]}
        require(0 <= counts["retained"] <= counts["admitted"] <= scheduled
                and all(counts[operation] >= 0 for operation in OPERATIONS),
                f"Invalid rolling counts at {key}")
        totals[method]["scheduled"] += scheduled
        for field, count in counts.items():
            totals[method][field] += count

    check(len(seen), 48 * 2 * len(METHODS), "Rolling updates by method")
    for method, admitted in zip(METHODS, (343, 348, 348), strict=True):
        counts = totals[method]
        counts["operations"] = sum(counts[name] for name in OPERATIONS)
        check(counts, dict(scheduled=442, admitted=admitted, retained=124, setups=92,
                           extra_issues=33, publications=166, operations=291), method)
    return totals


def launch(roster, bases, profiles, scheduled):
    """Enumerate legal strengthenings for one fresh domain with own-outcome views."""
    approvals = [tuple(h for h in HOLDERS if roster[h] & base == base) for base in bases]
    choices = [[mask for mask in CUBE if mask & base == base
                and all(roster[h] & mask == mask for h in approved)]
               for base, approved in zip(bases, approvals, strict=True)]
    upper = tuple(map(max, choices))
    guard = max(g for g in CUBE if all(base | g in options
                                     for base, options in zip(bases, choices, strict=True)))
    reference = tuple(base | guard for base in bases)
    ties = [(i, j, sum(1 << (len(CUBE) * h) for h in HOLDERS
                        if (h in approvals[i]) == (h in approvals[j])))
            for i, j in combinations(range(len(bases)), 2)]

    def admitted(masks):
        allowed = ALL_CASES
        for i, j, observers in ties:
            allowed &= ~((TRUTH[masks[i]] ^ TRUTH[masks[j]]) * observers)
        return allowed

    protected = admitted(reference)
    legal = {}
    for masks in product(*choices):
        allowed = admitted(masks)
        if not protected & ~allowed:
            legal[masks] = allowed

    union = tuple(reduce(or_, column) for column in zip(*legal))
    require(union in legal, "The coordinatewise union must be legal")
    union_admits = legal[union]
    fallback_admits = legal[upper] if upper in legal else legal[reference]
    envelope = ALL_CASES
    for i, j, observers in ties:
        impossible = (TRUTH[union[i]] & ~TRUTH[bases[j]]) | (TRUTH[union[j]] & ~TRUTH[bases[i]])
        envelope &= ~(impossible * observers)
    require(not reduce(or_, legal.values()) & ~envelope, "The envelope must contain all legal admissions")

    requests = sum(1 << (len(CUBE) * h + profiles[h]) for h in HOLDERS if scheduled >> h & 1)
    matches = requests & (TRUTH[bases[-1]] * ALL_HOLDERS)
    distinct = all(approvals) and len(set(approvals)) == len(bases)
    return dict(certified=int(envelope == union_admits), requests=requests.bit_count(),
                union_admitted=(requests & union_admits).bit_count(),
                fallback_admitted=(requests & fallback_admits).bit_count(),
                matching=matches.bit_count(),
                matching_union_admitted=(matches & union_admits).bit_count(),
                matching_fallback_admitted=(matches & fallback_admits).bit_count(),
                distinct_nonempty=int(distinct))


def launches(workload):
    results = {}
    distinct_rows = []
    for epoch, announcement, expected in (
        (1, "2020-10-01", (48, 218, 128, 127, 142, 92, 91, 35)),
        (2, "2025-08-15", (48, 224, 129, 123, 69, 59, 56, 10)),
    ):
        rows = []
        for history in range(1, 49):
            profiles, scheduled = workload[history, epoch]
            previous, _ = workload[history, epoch - 1]
            rows.append(launch(previous, MENUS[epoch], profiles, scheduled))
        totals = {field: sum(row[field] for row in rows) for field in rows[0]}
        check(tuple(totals.values()), expected, f"Launch replay for {announcement}")
        results[announcement] = {"launches": len(rows), **totals}
        distinct_rows.extend(row for row in rows if row["distinct_nonempty"])

    distinct_totals = {field: sum(row[field] for row in distinct_rows) for field in (
        "union_admitted", "fallback_admitted", "matching_union_admitted", "matching_fallback_admitted"
    )}
    check(tuple(distinct_totals.values()), (108, 108, 79, 79), "Distinct nonempty approval lists")
    combined = {field: sum(row[field] for row in results.values())
                for field in results["2020-10-01"]}
    return {**results, "combined": combined,
            "distinct_nonempty": {"launches": len(distinct_rows), **distinct_totals}}


def uk_biobank():
    routes = dict(
        legacy_use={"in_original_term", "prior_copy"},
        platform_use={"in_original_term", "workspace", "agreement", "training"},
        platform_extension={"approved_extension", "workspace", "agreement", "training"},
    )
    fields = sorted(set().union(*routes.values()))
    profiles = [dict(zip(fields, bits, strict=True)) for bits in product((False, True), repeat=len(fields))]
    approvals = {route: sum(all(row[field] for field in required) for row in profiles)
                 for route, required in routes.items()}
    check((len(profiles), approvals), (64, dict(legacy_use=16, platform_use=4, platform_extension=4)),
          "UK Biobank Boolean model")
    return dict(profiles=len(profiles), **approvals)


def main():
    workload = actions_workload()
    results = dict(fixed_histories=fixed_histories(), github_actions_rolling=rolling_actions(workload),
                   github_actions_launches=launches(workload), uk_biobank=uk_biobank())
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
