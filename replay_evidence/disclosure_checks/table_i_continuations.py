"""Reproduce the five-holder continuation in Supplementary Section II-A by enumerating Boolean reviews."""
import json
from itertools import combinations, product

FACTS = "ABCDEF"
PROFILES = range(1 << len(FACTS))


def mask(facts):
    return sum(1 << FACTS.index(fact) for fact in facts)


def label(profile):
    return "".join(fact for i, fact in enumerate(FACTS) if profile & (1 << i))


def accepts(rule, review):
    return rule & review == rule


def tied_pairs(rules, roster, holder):
    outcomes = [tuple(accepts(rule, review) for review in roster) for rule in rules]
    view = [(row[holder], sum(row)) for row in outcomes]
    return [(i, j) for i, j in combinations(range(len(rules)), 2) if view[i] == view[j]]


def agrees(encoding, pairs, review):
    return all(accepts(encoding[i], review) == accepts(encoding[j], review) for i, j in pairs)


def reproduce(data):
    rounds = json.loads((data / "r61-audit" / "rounds.json").read_text(encoding="utf-8"))
    case = rounds["additional_example"]
    roster = tuple(map(mask, case["holders"]))
    archive = tuple(map(mask, case["earlier_installation"]))
    base = tuple(map(mask, case["current_bases"]))
    passes = [tuple(map(mask, row)) for row in case["sync_and_lexicographic_in_place"]]
    assert roster == tuple(map(mask, ["ABDF", "ABCE", "ABCF", "DF", "ABE"]))
    assert archive == tuple(map(mask, ["BF", "BC", "DF"]))
    assert base == tuple(map(mask, ["D", "C", "BE", "AF"]))
    assert len(passes) == 4 and passes[-1] == tuple(map(mask, ["D", "BC", "BE", "ABF"]))
    holders = range(len(roster))
    archive_ties = [tied_pairs(archive, roster, h) for h in holders]
    current_ties = [tied_pairs(base, roster, h) for h in holders]
    protected = [
        [p for p in PROFILES if agrees(archive, archive_ties[h], p) and agrees(base, current_ties[h], p)]
        for h in holders
    ]
    choices = [
        [p for p in PROFILES if accepts(rule, p) and all(
            accepts(rule, review) == accepts(p, review) for review in roster
        )]
        for rule in base
    ]
    legal = {
        enc for enc in product(*choices)
        if all(agrees(enc, current_ties[h], p) for h in holders for p in protected[h])
    }
    assert not legal.intersection(passes[:3])
    assert legal == {base, passes[3]}

    # Include the unedited profile here, unlike the change-and-rule counts below.
    coverage = [
        sum(agrees(archive, archive_ties[h], p) and agrees(enc, current_ties[h], p)
            for h in holders for p in PROFILES)
        for enc in (base, passes[3])
    ]
    counts = {
        key: dict(review_changes=0, change_rule_pairs=0, eligible=0, two_round_stays=0, full_stays=0)
        for key in ("all", "one_fact")
    }
    witnesses = []
    for h, prior in enumerate(roster):
        for proposed in PROFILES:
            if prior == proposed:
                continue
            next_roster = roster[:h] + (proposed,) + roster[h + 1:]
            next_lists = {
                tuple(j for j, p in enumerate(next_roster) if accepts(rule, p)) for rule in base
            }
            assert len(next_lists) == len(base) and () not in next_lists
            # Check the next publication on every profile still held, including
            # both versions of the changed review. Adding one common guard
            # to the next masks preserves every equality verified here.
            next_publication_ok = all(
                agrees(base, tied_pairs(base, next_roster, j), p)
                for j in holders
                for p in {roster[j], next_roster[j]}
            )
            compatible_archive = agrees(archive, archive_ties[h], proposed)
            stays = [
                compatible_archive and agrees(enc, current_ties[h], proposed)
                for enc in (base, passes[3])
            ]
            assert not any(stays) or next_publication_ok
            assert stays[0] <= stays[1]
            eligible_rules = [label(rule) for rule in base if accepts(rule, proposed)]
            one_fact = (prior ^ proposed).bit_count() == 1
            for key in ("all", "one_fact") if one_fact else ("all",):
                row = counts[key]
                row["review_changes"] += 1
                row["change_rule_pairs"] += len(base)
                row["eligible"] += len(eligible_rules)
                row["two_round_stays"] += len(eligible_rules) * stays[0]
                row["full_stays"] += len(eligible_rules) * stays[1]
            if one_fact and stays == [False, True] and eligible_rules:
                witnesses.append(dict(holder=h + 1, before=label(prior), after=label(proposed),
                                      eligible_rules=eligible_rules))
    return dict(coverage=coverage, counts=counts, single_fact_witnesses=witnesses)
