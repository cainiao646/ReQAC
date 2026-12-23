"""Fixed-branch Boolean experiment. No external dependencies or archived services."""
from dataclasses import dataclass
from functools import cache
from itertools import combinations, product
from math import prod
from time import perf_counter_ns


CAP = 16
BUDGET = 32
UNKNOWN = ("greatest", "two_checked", "checked_fallback")


def contains(profile, mask):
    return profile & mask == mask


def bits(integers):
    while integers:
        bit = integers & -integers
        yield bit.bit_length() - 1
        integers ^= bit


@cache
def truth(width):
    return tuple(sum(1 << y for y in range(1 << width) if contains(y, mask))
                 for mask in range(1 << width))


def ties(menu, roster, holder, linked):
    visible = (roster[holder], roster[(holder + 1) % len(roster)]) if linked else (roster[holder],)
    signatures = [tuple(contains(y, x) for y in visible) for x in menu]
    return tuple((i, j) for i, j in combinations(range(len(menu)), 2) if signatures[i] == signatures[j])


@dataclass
class Work:
    encoding_ns: int = 0
    search_ns: int = 0
    validation_ns: int = 0
    checks: int = 0
    attempts: int = 0
    sweeps: int = 0
    ranked: int = 0
    order_steps: int = 0


@dataclass
class Answer:
    masks: tuple
    status: str
    bound: int | None
    work: Work


@dataclass
class Branch:
    bases: tuple
    upper: tuple
    reference: tuple
    table: tuple
    views: tuple
    archive: tuple
    issued: tuple
    reference_space: tuple
    required: tuple
    issued_only: tuple
    has_guard: bool


def admissions(z, view, table):
    accepted = (1 << len(table)) - 1
    for i, j in view:
        accepted &= ~(table[z[i]] ^ table[z[j]])
    return accepted


def merge(views, scopes):
    combined = {}
    for view, scope in zip(views, scopes, strict=True):
        for pair in view:
            combined[pair] = combined.get(pair, 0) | scope
    return tuple((i, j, scope) for (i, j), scope in combined.items())


def encode_branch(pre, archive, link):
    bases = tuple(pre["menu"])
    roster = pre["roster"]
    table = truth(pre["width"])
    full = len(table) - 1
    views = tuple(ties(bases, roster, h, link) for h in range(len(roster)))
    old = tuple(pre["old"]) if archive else ()
    previous = tuple(admissions(old, ties(old, roster, h, link), table) for h in range(len(roster)))
    issued = tuple(1 << y for y in roster)
    assert all(held & prior for held, prior in zip(issued, previous, strict=True))
    upper = [full] * len(bases)
    guard = full
    for i, base in enumerate(bases):
        for profile in roster:
            if contains(profile, base):
                upper[i] &= profile
                guard &= profile
    reference = tuple(base | guard for base in bases)
    has_guard = all(admissions(reference, view, table) & held
                    for view, held in zip(views, issued, strict=True))
    if not has_guard:
        reference = bases
    reference_space = tuple(prior & admissions(reference, view, table)
                            for view, prior in zip(views, previous, strict=True))
    required = merge(views, tuple(a | b for a, b in zip(issued, reference_space, strict=True)))
    return Branch(bases, tuple(upper), reference, table, views, previous, issued, reference_space,
                  required, merge(views, issued), has_guard)


def valid(branch, masks, obligations=None):
    if masks is None:
        return False
    obligations = branch.required if obligations is None else obligations
    return (all(contains(mask, lo) and contains(hi, mask)
                for mask, lo, hi in zip(masks, branch.bases, branch.upper, strict=True))
            and all(not (scope & (branch.table[masks[i]] ^ branch.table[masks[j]]))
                    for i, j, scope in obligations))


def check(branch, masks, work, obligations=None):
    start = perf_counter_ns()
    result = valid(branch, masks, obligations)
    work.validation_ns += perf_counter_ns() - start
    work.checks += 1
    return result


def propagate(branch, obligations, work, passes=None):
    start = perf_counter_ns()
    masks = branch.upper
    remaining = passes
    while remaining is None or remaining > 0:
        updated = list(masks)
        for i, j, scope in obligations:
            readable = masks if passes is not None else updated
            a, b = branch.table[readable[i]], branch.table[readable[j]]
            for y in bits(scope & a & ~b):
                updated[j] &= y
            for y in bits(scope & b & ~a):
                updated[i] &= y
        work.sweeps += 1
        if not all(contains(new, base) for new, base in zip(updated, branch.bases, strict=True)):
            masks = None
            break
        if tuple(updated) == masks:
            break
        masks = tuple(updated)
        if remaining is not None:
            remaining -= 1
    work.search_ns += perf_counter_ns() - start
    return masks


def publish_without_schedule(method, branch):
    work = Work()
    if method == "two_checked":
        proposal = propagate(branch, branch.required, work, passes=2)
    elif method == "checked_fallback" and branch.has_guard:
        proposal = propagate(branch, branch.issued_only, work)
    else:
        proposal = propagate(branch, branch.required, work)
    if check(branch, proposal, work):
        return Answer(proposal, "closure", None, work)
    assert method != "greatest" and check(branch, branch.reference, work)
    return Answer(branch.reference, "reference", None, work)


def admitted(branch, masks, requests):
    return tuple(h for h, y in requests
                 if (branch.archive[h] & admissions(masks, branch.views[h], branch.table)) >> y & 1)


def domains(branch, high):
    return tuple(tuple(mask for mask in range(len(branch.table))
                       if contains(mask, low) and contains(cap, mask))
                 for low, cap in zip(branch.bases, high, strict=True))


def known_baseline(branch, greatest, requests):
    eligible = tuple((h, y) for h, y in requests if branch.archive[h] >> y & 1)
    known = tuple((h, y, branch.views[h]) for h, y in eligible)
    return known, domains(branch, greatest)


def objective(masks, known):
    return sum(all(contains(y, masks[i]) == contains(y, masks[j]) for i, j in view)
               for _, y, view in known)


def bounded_exact(branch, incumbent, known, choices):
    work = Work()
    start = perf_counter_ns()
    best = objective(incumbent, known)
    if best == len(known):
        work.encoding_ns = perf_counter_ns() - start
        assert check(branch, incumbent, work)
        return Answer(incumbent, "proved", best, work)
    # Encode per-candidate effects for the full finite relaxation before the check budget.
    # Bounds come from the greatest legal tuple; no eventual legal tuple is pruned.
    effects = tuple({mask: sum(1 << k for k, (_, y, _) in enumerate(known) if contains(y, mask))
                     for mask in column} for column in choices)
    pair_requests = {}
    for k, (_, _, view) in enumerate(known):
        for pair in view:
            pair_requests[pair] = pair_requests.get(pair, 0) | (1 << k)
    by_score = [[] for _ in range(len(known) + 1)]
    work.encoding_ns = perf_counter_ns() - start

    start = perf_counter_ns()
    for masks in product(*choices):
        columns = tuple(effects[i][mask] for i, mask in enumerate(masks))
        split = 0
        for (i, j), scope in pair_requests.items():
            split |= (columns[i] ^ columns[j]) & scope
        score = len(known) - split.bit_count()
        if score > best:
            by_score[score].append(masks)
    work.ranked = prod(map(len, choices))
    work.search_ns = perf_counter_ns() - start

    for score in range(len(known), best, -1):
        for masks in by_score[score]:
            if work.attempts == BUDGET:
                assert check(branch, incumbent, work)
                return Answer(incumbent, "budget", score, work)
            work.attempts += 1
            if check(branch, masks, work):
                assert score == objective(masks, known)
                assert check(branch, masks, work)
                return Answer(masks, "proved", score, work)
    assert check(branch, incumbent, work)
    return Answer(incumbent, "proved", best, work)


def scan_repair(branch, incumbent, known):
    work = Work()
    start = perf_counter_ns()
    indexes = tuple(h for h, _, _ in known)
    obligations = {h: (view, 1 << y) for h, y, view in known}
    orders = (indexes, indexes[::-1], tuple(sorted(indexes, key=lambda h: (len(obligations[h][0]), h))))
    best = objective(incumbent, known)
    chosen = frozenset(h for h, y, view in known
                       if all(contains(y, incumbent[i]) == contains(y, incumbent[j]) for i, j in view))
    memo = {frozenset(): incumbent, chosen: incumbent}
    work.encoding_ns = perf_counter_ns() - start

    def try_subset(subset):
        nonlocal best, chosen, incumbent
        work.order_steps += 1
        if subset not in memo:
            if work.attempts == BUDGET:
                return None
            start = perf_counter_ns()
            combined = {(i, j): scope for i, j, scope in branch.required}
            for h in sorted(subset):
                view, scope = obligations[h]
                for pair in view:
                    combined[pair] = combined.get(pair, 0) | scope
            required = tuple((i, j, scope) for (i, j), scope in combined.items())
            work.search_ns += perf_counter_ns() - start
            work.attempts += 1
            candidate = propagate(branch, required, work)
            memo[subset] = candidate if check(branch, candidate, work, required) else None
        result = memo[subset]
        if result is not None:
            start = perf_counter_ns()
            score = objective(result, known)
            if score > best:
                best = score
                incumbent = result
                chosen = frozenset(h for h, y, view in known
                                   if all(contains(y, result[i]) == contains(y, result[j]) for i, j in view))
            work.search_ns += perf_counter_ns() - start
        return result

    for order in orders:
        accepted = frozenset()
        for h in order:
            if best == len(known) or work.attempts == BUDGET:
                break
            proposal = accepted | {h}
            if try_subset(proposal) is not None:
                accepted = proposal

    # One-for-one substitutions with an extra insertion from the residual list.
    anchor = chosen
    for remove in sorted(anchor):
        for add in indexes:
            if best == len(known) or work.attempts == BUDGET:
                break
            if add in anchor:
                continue
            repaired = (anchor - {remove}) | {add}
            if try_subset(repaired) is not None:
                for h in indexes:
                    if best == len(known) or work.attempts == BUDGET:
                        break
                    if h not in repaired:
                        try_subset(repaired | {h})

    assert check(branch, incumbent, work)
    status = "proved" if best == len(known) else ("budget" if work.attempts == BUDGET else "completed")
    return Answer(incumbent, status, len(known), work)


def enumerate_oracle(branch, roster, requests, greatest):
    """Independent direct equality audit over the original base/decision bounds."""
    profiles = tuple(range(len(branch.table)))
    # Build direct approved equivalence checks independently per observer.
    def compatible(masks, pairs, y):
        return all(contains(y, masks[i]) == contains(y, masks[j]) for i, j in pairs)

    archive = tuple(set(bits(scope)) for scope in branch.archive)
    requirements = tuple(tuple(sorted({y for y in ly if compatible(branch.reference, view, y)} | {p}))
                         for p, ly, view in zip(roster, archive, branch.views, strict=True))
    base_requirements = tuple(tuple(sorted({y for y in ly if compatible(branch.bases, view, y)} | {p}))
                              for p, ly, view in zip(roster, archive, branch.views, strict=True))
    choices = tuple(tuple(mask for mask in profiles
                          if contains(mask, base)
                          and all(contains(y, mask) == contains(y, base) for y in roster))
                    for base in branch.bases)
    best_score = -1
    best_masks = None
    legal = 0
    base_legal = 0
    attainable = set()
    base_attainable = set()
    base_best = -1
    current_maximum = [0] * len(branch.bases)
    base_maximum = [0] * len(branch.bases)
    for masks in product(*choices):
        okay = all(compatible(masks, view, y)
                   for view, ys in zip(branch.views, requirements, strict=True) for y in ys)
        base_okay = all(compatible(masks, view, y)
                        for view, ys in zip(branch.views, base_requirements, strict=True) for y in ys)
        assert not okay or base_okay
        if not base_okay:
            continue
        base_legal += 1
        keeps = {h for h, y in requests if y in archive[h] and compatible(masks, branch.views[h], y)}
        base_attainable.update(keeps)
        base_best = max(base_best, len(keeps))
        for i, mask in enumerate(masks):
            base_maximum[i] |= mask
        if not okay:
            continue
        legal += 1
        for i, mask in enumerate(masks):
            current_maximum[i] |= mask
        attainable.update(keeps)
        if len(keeps) > best_score:
            best_masks = masks
            best_score = len(keeps)
    assert tuple(current_maximum) == greatest and legal > 0 and valid(branch, best_masks)
    assert tuple(base_maximum) == greatest and base_attainable == attainable and base_best == best_score
    return Answer(best_masks, "oracle", best_score, Work()), {
        "oracle_assignments": prod(map(len, choices)),
        "legal_assignments": legal,
        "base_legal_assignments": base_legal,
        "individually_attainable": len(attainable),
        "joint_conflict": int(len(attainable) > best_score),
    }

