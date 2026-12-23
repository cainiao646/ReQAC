"""Independent enumeration of three sets of protected profiles from the R76 audit."""
import csv
import json
from collections import Counter, defaultdict
from itertools import product, combinations
from io import StringIO


def reproduce(data):
    def read(file):
        return (data / file).read_text(encoding="utf-8-sig")


    def csv_data(file):
        return list(csv.DictReader(StringIO(read(file))))
    def schedules(file):
        return {r["case"]:r for r in json.loads(read("r64-selection/" + file + ".json")) if r["case"].startswith("fresh-")}
    before, after = schedules("prepublication"), schedules("later")
    cells = csv_data("r71-validation/conditions.csv")
    known = {(r['case'],r['archive'],r['view'],r['method']):r for r in csv_data("r64-selection/outcomes.csv")}
    assert len(before) == len(after) == 192 and len(cells) == 768
    roster_ids = range(8)
    profiles = range(64)
    def truth(profile, mask):
        return (profile & mask) == mask
    def observers(roster, rules, linked):
        return [tuple((i,j) for i,j in combinations(range(4),2)
                      if all(truth(roster[g],rules[i])==truth(roster[g],rules[j])
                             for g in ([h,(h+1)%8] if linked else [h]))) for h in roster_ids]
    def matching(y, masks, pairs):
        return all(truth(y,masks[i]) == truth(y,masks[j]) for i,j in pairs)
    def option_table(rules, pairs, domains):
        return [set(y for y in domain if matching(y, rules, eq)) for eq,domain in zip(pairs,domains)]
    def seats(admissions, k):
        return frozenset(sorted(admissions)[:k])
    def union_masks(sets):
        def disjunction(ints):
            x = 0
            for y in ints:
                x |= y
            return x
        return tuple(disjunction(values) for values in zip(*sets))

    def cell_audit(row):
        key=(row['case'],row['archive'],row['view'])
        a=before[key[0]]
        menu, roster=a["menu"],a["roster"]
        cap=16-a["used"]
        assert cap==int(row["slots"])
        linked=key[2]=="linked"
        eq=observers(roster,menu,linked)
        domain=[set(profiles) for h in roster_ids]
        if key[1]=="prior":
            domain=option_table(a["old"],observers(roster,a["old"],linked),domain)
        reference=option_table(menu,eq,domain)
        legal=[[m for m in profiles if truth(m,x) and all(truth(y,m)==truth(y,x) for y in roster)] for x in menu]
        pool=defaultdict(list)
        # Eliminate identical checks across observers without merging their protected sets.
        requirements = {}
        for tag,radius in (("U",6),("within_one",1),("issued",0)):
            obligations=defaultdict(set)
            for h in roster_ids:
                for y in reference[h]:
                    if (y^roster[h]).bit_count()<=radius:
                        for ij in eq[h]:
                            obligations[ij].add(y)
            requirements[tag]=[(i,j,ys) for (i,j),ys in obligations.items()]
        for t in product(*legal):
            for tag,obligations in requirements.items():
                if all(all(truth(y,t[i]) == truth(y,t[j]) for y in ys) for i,j,ys in obligations):
                    pool[tag].append(t)
        assert len(pool["U"]) == int(row["legal"])
        selected={tag:union_masks(ts) for tag,ts in pool.items()}
        assert all(selected[k] in pool[k] for k in pool)
        selected["base"]=tuple(menu)
        for tag,arm in [('F','checked_fallback'),('two','two_checked'),('U','greatest')]:
            encoded=tuple(map(int,known[key+(arm,)]['masks'].split()))
            assert encoded in pool["U"]
            if tag=="U":
                assert encoded==selected[tag]
            selected[tag]=encoded
        nxt=after[key[0]]
        requests=dict(nxt["requests"])
        eligible=frozenset(h for h in roster_ids if truth(requests[h],menu[nxt["active"]]))
        assert len(eligible)==int(row['eligible_total'])
        allowed=lambda t: frozenset(h for h in roster_ids if requests[h] in domain[h] and matching(requests[h],t,eq[h]))
        admitted={k:allowed(t) for k,t in selected.items()}
        feasible={allowed(t) for t in pool["U"]}
        best=max(map(len,feasible))
        worst=min(map(len,feasible))
        assert worst == len(admitted['base'])
        assert frozenset().union(*feasible) in feasible
        assert best==int(known[key+("bounded_exact",)]["admitted"])==int(known[key+("scan_repair",)]["admitted"])
        assigned={k:seats(z,cap) for k,z in admitted.items()}
        for method in ("U","F","two"):
            assert len(assigned[method])==int(row['stays_'+method])
            assert len(assigned[method] & eligible)==int(row['eligible_'+method])
        counts = Counter(
            conditions=1, eligible=len(eligible), best=best,
            U_meets=int(len(admitted["U"]) == best),
            U_vs_F_gain=len((assigned["U"] - assigned["F"]) & eligible),
            U_vs_F_displaced=len((assigned["F"] - assigned["U"]) & eligible),
            U_loses_old_slot=len((assigned["base"] - assigned["U"]) & eligible),
            base_eligible_admitted=len(admitted["base"] & eligible),
        )
        for tag in ("base", "F", "U", "within_one", "issued"):
            counts[tag + "_eligible_kept"] = len(assigned[tag] & eligible)
        for tag in ("U", "within_one", "issued"):
            counts[tag + "_lost_base"] = len((admitted["base"] - admitted[tag]) & eligible)
        return counts


    totals = Counter()
    assert len({(row["case"], row["archive"], row["view"]) for row in cells}) == 768
    for row in cells:
        totals.update(cell_audit(row))
    return dict(totals)
