"""Costed renewal replay over frozen Boolean policy inputs.

The service sees each epoch at its start. All decisions preserve the specified
archive conditions. This models operation counts; it does not run key issuance
or cryptographic protocols.
"""
import argparse
from collections import defaultdict
from functools import lru_cache
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path

FACTS = 127
UNIVERSE = (1 << 128) - 1
TRUTH = tuple(sum(1 << y for y in range(128) if y & m == m) for m in range(128))
EMPTY = (0, UNIVERSE)
WEIGHTS = ((1, 1, 1), (4, 3, 1), (1, 1, 4))
METHODS = ("uniform", "protected")
HERE = Path(__file__).resolve().parent
INPUT = HERE.parents[1] / "data/original-rolling.json"


def active_bits(values):
    return sum(1 << h for h, value in enumerate(values) if value is not None)


def indices(bits):
    while bits:
        first = bits & -bits
        yield first.bit_length() - 1
        bits ^= first


@lru_cache(maxsize=4000)
def outcome_ties(facts, menu):
    return tuple(tuple((i, j) for i, j in combinations(range(len(menu)), 2)
                       if ((facts_h & menu[i]) == menu[i]) == ((facts_h & menu[j]) == menu[j]))
                 for facts_h in (f or 0 for f in facts))


@lru_cache(maxsize=16000)
def admission(masks, ties):
    distinguished = 0
    for i, j in ties:
        distinguished |= TRUTH[masks[i]] ^ TRUTH[masks[j]]
    return UNIVERSE ^ distinguished


@lru_cache(maxsize=18000)
def bounds(facts, group, menu):
    upper = [FACTS] * len(menu)
    shared = FACTS
    for h in indices(group):
        for index, mask in enumerate(menu):
            if facts[h] & mask == mask:
                shared &= facts[h]
                upper[index] &= facts[h]
    return tuple(upper), tuple(shared | mask for mask in menu)


@lru_cache(maxsize=100000)
def compile_group(method, domain, facts, menu, group):
    """Return masks or None. Preserve uniform admissions wherever feasible."""
    ties = outcome_ties(facts, menu)
    upper, uniform = bounds(facts, group, menu)
    sizes = [(h, issued, archive) for h, (issued, archive) in enumerate(domain)
             if issued or (group >> h) & 1]
    uniform_feasible = all(issued & ~admission(uniform, ties[h]) == 0
                           for h, issued, _ in sizes)
    if method == "uniform":
        return uniform if uniform_feasible else None
    reference = uniform if uniform_feasible else menu
    required = defaultdict(int)
    for h, issued, archive in sizes:
        keep = issued | (archive & admission(reference, ties[h]))
        for pair in ties[h]:
            required[pair] |= keep
    masks = list(upper)
    while True:
        previous = tuple(masks)
        for (i, j), keep in required.items():
            unequal = keep & (TRUTH[masks[i]] ^ TRUTH[masks[j]])
            for f in indices(unequal):
                if f & masks[i] == masks[i]:
                    masks[j] &= f
                else:
                    masks[i] &= f
            if (masks[i] & menu[i]) != menu[i] or (masks[j] & menu[j]) != menu[j]:
                return None
        if previous == tuple(masks):
            return previous


def subgroups(members):
    choice = members
    while choice:
        yield choice
        choice = (choice - 1) & members
    yield 0


def arm_options(method, state, facts, menu, renew):
    homes, domains = state
    all_options = []
    for d, domain in enumerate(domains):
        members = sum(1 << h for h, home in enumerate(homes)
                      if home == d and facts[h] is not None)
        candidate = sum(1 << h for h in indices(members)
                        if not (renew >> h & 1) or (domain[h][1] >> facts[h] & 1))
        options = []
        for group in subgroups(candidate):
            masks = (compile_group(method, domain, facts, menu, group) if group else ())
            if masks is not None:
                options.append((members ^ group, group, masks))
        all_options.append(tuple(options))
    return all_options


def object_counts(plan, renew):
    spilled = sum(t[0] for t in plan)
    return (int(bool(spilled)), (spilled & ~renew).bit_count(),
            sum(bool(t[1]) for t in plan) + int(bool(spilled)))


def price(counts, weights):
    return sum(a*b for a, b in zip(counts, weights))


def plan_key(plan, renew, weights, use_price):
    counts = object_counts(plan, renew)
    moved = sum(t[0].bit_count() for t in plan)
    preference = tuple(-t[1] for t in plan)  # stable group tie-break
    if use_price:
        return price(counts, weights), counts[1], moved, counts[2], preference
    return moved, preference


def greedy(options, renew, weights, use_price):
    # Combine independent old domains. One pooled fallback domain can be shared
    # by every displaced holder, so only its presence couples the decisions.
    choices = {False: ()}
    for domain in options:
        nxt = {}
        for prefix in choices.values():
            for item in domain:
                group = prefix + (item,)
                spilled = any(x[0] for x in group)
                if spilled not in nxt or plan_key(group, renew, weights, use_price) < plan_key(
                    nxt[spilled], renew, weights, use_price
                ):
                    nxt[spilled] = group
        choices = nxt
    return min(choices.values(), key=lambda p: plan_key(p, renew, weights, use_price))


def do_publish(domain, group, masks, facts, menu, issues):
    ties = outcome_ties(facts, menu)
    revised = []
    for h, (issued, archive) in enumerate(domain):
        if group >> h & 1:
            actual = tuple((facts[h] & x) == x for x in masks)
            assert actual == tuple((facts[h] & p) == p for p in menu)
        if issues >> h & 1:
            version = 1 << facts[h]
            assert archive & version
            issued |= version
        if issued:
            archive &= admission(masks, ties[h])
            assert not issued & ~archive
        revised.append((issued, archive))
    return tuple(revised)


def advance(method, state, row, plan):
    facts, menu, renew = row
    homes, domains = state
    next_homes = list(homes)
    next_domains = list(domains)
    spilled = sum(p[0] for p in plan)
    assert sum(p[1] for p in plan) + spilled == active_bits(facts)
    for d, (_, group, masks) in enumerate(plan):
        if group:
            next_domains[d] = do_publish(domains[d], group, masks, facts, menu, group & renew)
    if spilled:
        fallback = (EMPTY,) * len(homes)
        fallback_masks = compile_group(method, fallback, facts, menu, spilled)
        assert fallback_masks is not None
        for h in indices(spilled):
            next_homes[h] = len(domains)
        next_domains.append(do_publish(fallback, spilled, fallback_masks, facts, menu, spilled))
    # A domain containing no current assignment is retired. Earlier valid
    # archives remain locally valid, but no new credentials or ciphertexts
    # enter the retired domain. With these fixtures exits are irreversible.
    assigned = sorted(set(next_homes))
    translation = {d: i for i, d in enumerate(assigned)}
    return (tuple(translation[d] for d in next_homes), tuple(next_domains[d] for d in assigned))


def initial(method, first):
    n = len(first[0])
    domain = (EMPTY,) * n
    facts, menu, renew = first
    assert renew == active_bits(facts) == (1 << n) - 1
    masks = compile_group(method, domain, facts, menu, renew)
    assert masks is not None
    return (0,) * n, (do_publish(domain, renew, masks, facts, menu, renew),)


def run_online(method, seq, weights, use_price):
    state = initial(method, seq[0])
    total = [0, 0, 0]
    for row in seq[1:]:
        opts = arm_options(method, state, *row)
        plan = greedy(opts, row[2], weights, use_price)
        # For small rosters also verify the separable optimizer's result
        # directly against every possible group combination.
        if len(row[0]) <= 4:
            brute = min(product(*opts), key=lambda p: plan_key(p, row[2], weights, use_price))
            assert plan_key(plan, row[2], weights, use_price) == plan_key(
                brute, row[2], weights, use_price
            )
        total = [a+b for a, b in zip(total, object_counts(plan, row[2]))]
        state = advance(method, state, row, plan)
    return tuple(total)


def offline(method, seq, weights):
    """Enumerate all service-group actions for these fixed compilers."""
    @lru_cache(None)
    def visit(pos, state):
        if pos == len(seq):
            return 0
        row = seq[pos]
        return min(price(object_counts(plan, row[2]), weights) +
                   visit(pos+1, advance(method, state, row, plan))
                   for plan in product(*arm_options(method, state, *row)))
    value = visit(1, initial(method, seq[0]))
    return value, visit.cache_info().currsize


def sequence(trajectory, owners=None, rounds=None):
    if owners is None:
        owners = range(len(trajectory[0]["facts"]))
    result = tuple((tuple(row["facts"][h] for h in owners), tuple(row["menu"]),
                    sum(1 << i for i, h in enumerate(owners) if h in row["renew"]))
                   for row in trajectory[:rounds])
    for left, right in zip(result, result[1:]):
        for h, (before, after) in enumerate(zip(left[0], right[0])):
            assert before is not None or after is None
            assert before == after or after is None or (right[2] >> h & 1)
    return result


def replay(items):
    output = []
    for row in items:
        seq = sequence(row["trajectory"])
        short = sequence(row["trajectory"], tuple(range(4)), 5)
        all_runs = []
        for weights in WEIGHTS:
            for method in METHODS:
                rule = run_online(method, seq, weights, False)
                priced = run_online(method, seq, weights, True)
                short_u = price(run_online(method, short, weights, False), weights)
                short_c = price(run_online(method, short, weights, True), weights)
                opt, states = offline(method, short, weights)
                assert opt <= min(short_u, short_c)
                all_runs.append(dict(method=method, weights=weights, priced=priced, retain=rule,
                                     retainCost=price(rule,weights), pricedCost=price(priced,weights),
                                     projected=dict(online=short_c, retain=short_u,
                                                    offline=opt, states=states)))
        output.append(dict(source=row["source"], id=row["id"], methods=all_runs))
    return output


def derived_summary(output):
    aggregate = []
    for source in sorted({r["source"] for r in output}):
        rows = [r for r in output if r["source"] == source]
        for weights in WEIGHTS:
            for method in METHODS:
                arms = [next(x for x in r["methods"] if x["method"] == method and x["weights"] == weights)
                        for r in rows]
                deltas = [r["pricedCost"]-r["retainCost"] for r in arms]
                aggregate.append(dict(source=source, weights=weights, compiler=method,
                                      fullRetain=sum(a["retainCost"] for a in arms),
                                      fullPriced=sum(a["pricedCost"] for a in arms),
                                      pricedCounts=tuple(map(sum,zip(*(a["priced"] for a in arms)))),
                                      cheaperEqualCostlier=[sum((d>0)-(d<0)==s for d in deltas) for s in (-1,0,1)],
                                      shortOnline=sum(a["projected"]["online"] for a in arms),
                                      shortOffline=sum(a["projected"]["offline"] for a in arms)))
    return aggregate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--extra", type=Path, help="JSON file with additional fixed policy trajectories")
    parser.add_argument("--output", type=Path, default=HERE/"results.json")
    args = parser.parse_args()
    raw = INPUT.read_bytes()
    digest = sha256(raw).hexdigest()
    assert digest == "9501fec6396f29a47a41dbaf69293824ec7eca7682ea52872a49b3ac82a0fd9b"
    rows = [x for x in json.loads(raw)["rows"] if x["split"] == "evaluation"]
    extra_hash = None
    if args.extra:
        extra = args.extra.read_bytes()
        extra_hash = sha256(extra).hexdigest()
        rows.extend(json.loads(extra)["rows"])
    results = replay(rows)
    summary = derived_summary(results)
    args.output.write_text(json.dumps(dict(inputSha256=digest, additionalSha256=extra_hash, rows=results,
                                           summary=summary),indent=2)+"\n", encoding="utf-8")
    for row in summary:
        print(row)


if __name__ == "__main__":
    main()
