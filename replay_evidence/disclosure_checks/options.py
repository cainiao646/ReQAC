"""Recompute the three extra disclosure views from the archived six-fact schedules."""
from itertools import combinations, product


PROFILES = range(64)
PROFILE_BITS = tuple(
    sum(1 << profile for profile in PROFILES if profile & mask == mask)
    for mask in PROFILES
)
ARMS = ("U", "F", "one")


def approvals(mask, roster):
    return sum(1 << holder for holder, profile in enumerate(roster) if profile & mask == mask)


def ties(approval_masks, view, holders):
    masks = []
    for holder in range(holders):
        known = 1 << holder
        if view.startswith("linked"):
            known |= 1 << ((holder + 1) % holders)
        if view == "full":
            known = (1 << holders) - 1
        masks.append(tuple(
            (i, j) for i, j in combinations(range(len(approval_masks)), 2)
            if (approval_masks[i] ^ approval_masks[j]) & known == 0
            and (not view.endswith("_count")
                 or approval_masks[i].bit_count() == approval_masks[j].bit_count())
        ))
    return tuple(masks)


def admitted_profiles(masks, classes, archive):
    total = 0
    for holder, pairs in enumerate(classes):
        split = 0
        for i, j in pairs:
            split |= PROFILE_BITS[masks[i]] ^ PROFILE_BITS[masks[j]]
        total |= (~split & PROFILE_BITS[0]) << (holder * len(PROFILES))
    return total & archive


def synchronous_pass(masks, classes, protected):
    result = list(masks)
    for holder, pairs in enumerate(classes):
        safe = (protected >> (holder * len(PROFILES))) & PROFILE_BITS[0]
        for i, j in pairs:
            for source, target in ((i, j), (j, i)):
                profiles = safe & PROFILE_BITS[masks[source]]
                for bit in (1, 2, 4, 8, 16, 32):
                    if profiles & ~PROFILE_BITS[bit]:
                        result[target] &= ~bit
    return tuple(result)


def options_cell(case, pre, later, archive, view):
    roster, bases = pre["roster"], tuple(pre["menu"])
    assert pre["width"] == 6 and len(roster) == 8 and len(bases) == 4
    current = tuple(approvals(base, roster) for base in bases)
    domains = tuple(
        tuple(mask for mask in PROFILES if mask & base == base and approvals(mask, roster) == approved)
        for base, approved in zip(bases, current, strict=True)
    )
    classes = ties(current, view, len(roster))
    old = (1 << (len(roster) * len(PROFILES))) - 1
    if archive == "prior":
        history = pre["old"]
        old = admitted_profiles(history, ties(tuple(approvals(m, roster) for m in history), view, len(roster)), old)
    base_options = admitted_profiles(bases, classes, old)
    greatest = [0] * len(bases)
    attainable = 0
    legal = {}
    for proposal in product(*domains):
        options = admitted_profiles(proposal, classes, old)
        if base_options & ~options:
            continue
        for i, mask in enumerate(proposal):
            greatest[i] |= mask
        legal[proposal] = options
        attainable |= options
    greatest = tuple(greatest)
    assert greatest in legal

    # The per-rule support domain has a unique upper mask. The shared guard yields
    # the safe reference used to check proposals and to propagate obligations.
    upper = tuple(max(domain, key=int.bit_count) for domain in domains)
    guard = len(PROFILES) - 1
    for mask in upper:
        guard &= mask
    reference = tuple(base | guard for base in bases)
    protected = legal[reference]
    fallback = upper if upper in legal else reference
    first = synchronous_pass(upper, classes, protected)
    one = first if first in legal else reference
    second = synchronous_pass(first, classes, protected)
    two = second if second in legal else reference
    assert two == greatest, (case, archive, view, two, greatest)

    requests = sorted(later["requests"])
    eligible_rule = bases[later["active"]]
    slots = 16 - pre["used"]
    row = {"case": case, "archive": archive, "view": view}
    for name, masks in zip(ARMS, (greatest, fallback, one), strict=True):
        options = legal[masks]
        accepted = [
            profile for holder, profile in requests
            if (options >> (len(PROFILES) * holder + profile)) & 1
        ]
        row[f"covers_{name}"] = int(attainable == options)
        row[f"eligible_{name}"] = sum(p & eligible_rule == eligible_rule for p in accepted[:slots])
    return row
