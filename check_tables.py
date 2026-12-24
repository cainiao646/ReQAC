"""Recalculate and check Tables I–V and S1–S5 from the prepared artifact.

To run independently, first run reproduce.py all --output results.
Then run python -B check_tables.py results.
"""
import argparse
from pathlib import Path
import csv
import json
import sys
from collections import Counter, defaultdict
from functools import reduce
from itertools import combinations, product
from operator import and_, or_
from statistics import median

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def indexed(exp, *paths):
    return {r["case"]: r for p in paths for r in json.loads((exp / p).read_text(encoding="utf-8-sig"))}


def scale(exp, cert):
    """Rebuild the two-round eligibility filter before counting inference depths."""
    depths = {(r["group"], r["case"]): r for r in rows(exp / "r100-submission-audit/depth.csv")
              if r["cohort"] == "scale"}
    assert len(depths) == 400
    totals = Counter()
    for label, case, view, width, bases, roster, history, *_ in cert.stress_cases():
        state = cert.prepare(bases, roster, history, view == "linked")
        solution = cert.derive(bases, roster, width, state)
        d = depths[label, case]
        approved = [tuple(i for i, r in enumerate(roster) if r & b == b) for b in bases]
        distinct = int(bool(all(approved) and len(set(approved)) == len(bases)))
        assert distinct == int(d["nonempty_distinct"])
        upper = [reduce(and_, (roster[i] for i in group), (1 << width)-1) for group in approved]
        guard = reduce(and_, upper)
        reference = [b | guard for b in bases]
        for _ in range(2):
            old = upper[:]
            for profile, prior, pairs in state:
                rules = prior + tuple((reference[i], reference[j]) for i, j in pairs)
                for i, j in pairs:
                    upper[j] &= cert.close(old[i], rules)
                    if old[i] & profile == old[i]:
                        upper[j] &= profile
        done = tuple(upper) == solution
        depth = int(d["synchronous_depth"])
        for mask, usable in (("limited", done), ("converged", True)):
            for test, passed in (("two", 0 <= depth <= 2), ("full", depth >= 0)):
                totals[mask, test] += usable and passed
                totals[mask, test, "subset"] += usable and passed and distinct
    matrix = [[totals[m, t], totals[m, t, "subset"]] for m in ("limited", "converged") for t in ("two", "full")]
    print("I (two-step/full for limited and converged synthesis)", matrix, flush=True)
    assert matrix == [[324, 166], [385, 195], [325, 167], [388, 196]]
    return matrix


def retention(s, routing):
    """Replay all four arms. Compare holder-order slots and retention-first stays separately."""
    totals = defaultdict(Counter)
    for row in routing.conditions:
        name, hist, view = (row[k] for k in ("case", "archive", "view"))
        pre, post = routing.pre[name], routing.post[name]
        branch = s.encode_branch(pre, hist == "prior", view == "linked")
        proposals = {k: s.publish_without_schedule(method, branch).masks for k, method in
                     [("F", "checked_fallback"), ("two", "two_checked"), ("U", "greatest")]}
        first = s.propagate(branch, branch.required, s.Work(), passes=1)
        proposals["one"] = first if s.valid(branch, first) else branch.reference
        active = pre["menu"][post["active"]]
        allowed = {h for h, y in post["requests"] if y & active == active}
        for k, masks in proposals.items():
            admitted = sorted(s.admitted(branch, masks, post["requests"]))
            cap = min(int(row["slots"]), len(admitted))
            assert len(admitted) == int(row["admitted_" + k])
            assert len(allowed.intersection(admitted[:cap])) == int(row["eligible_" + k])
            key = (name, hist, view, "audit")
            routing.out[key] = dict(masks=" ".join(map(str, masks)),
                                    admitted_holders=" ".join(map(str, admitted)), local=cap)
            try:
                kept = next(group for n in range(cap, -1, -1) for group in combinations(admitted, n)
                            if routing.next_valid(row, "audit", group) != "infeasible")
            finally:
                del routing.out[key]
            totals[k].update(coverage=int(row["covers_" + k]), admitted=len(admitted),
                             in_slots=len(allowed.intersection(admitted[:cap])),
                             retained=len(allowed.intersection(kept)))
    matrix = [[totals[k][field] for field in ("coverage", "admitted", "in_slots", "retained")]
              for k in ("F", "one", "two", "U")]
    print("IV (coverage, admitted, in slots, retained)", matrix, flush=True)
    assert matrix == [[396,3622,579,441], [734,3777,631,479], [753,3783,632,481], [753,3783,632,481]]
    return matrix


def strata(exp, s):
    """An admission varies iff some feasible encoding admits it but the reference does not."""
    pre = indexed(exp, "r64-selection/prepublication.json", "r93-scheduling/holdout_prepublication.json")
    post = indexed(exp, "r64-selection/later.json", "r93-scheduling/holdout_later.json")
    counts = defaultdict(Counter)
    for row in rows(exp / "r93-scheduling/conditions.csv"):
        cohort, name = row["cohort"], row["case"]
        if cohort not in ("fresh", "holdout"):
            continue
        br = s.encode_branch(pre[name], row["archive"] == "prior", row["view"] == "linked")
        def admitted(masks):
            return tuple(a & s.admissions(masks, v, br.table) for a, v in zip(br.archive, br.views))
        base = admitted(br.bases)
        guarded = br.reference_space
        union = [0] * len(base)
        for masks in product(*s.domains(br, br.upper)):
            space = admitted(masks)
            if all(not (must & ~have) for must, have in zip(guarded, space)):
                union = [a | b for a,b in zip(space, union)]
        assert all(not (a & ~b) for a,b in zip(base, guarded))
        # deadline.py independently verifies equal unions for the two references.
        active = br.bases[post[name]["active"]]
        for refname, ref in (("base", base), ("guard", guarded)):
            delta = [a & ~r for a,r in zip(union, ref)]
            observed = [y for h,y in post[name]["requests"] if delta[h] >> y & 1]
            for j, differs in enumerate((any(delta), bool(observed), any(y & active == active for y in observed))):
                if differs:
                    counts[cohort, refname, j].update(n=1, certified=int(bool(row["certificate_depth"])))
    matrix = [[[counts[cohort, ref, j][field] for field in ("certified", "n")]
               for cohort in ("fresh", "holdout") for ref in ("base", "guard")] for j in range(3)]
    print("S3 (certified, total)", matrix, flush=True)
    assert matrix == [[[571,587],[477,493],[196,205],[167,176]], [[253,266],[138,150],[106,112],[61,67]], [[117,125],[72,80],[57,60],[38,41]]]
    return matrix


def speed(root):
    saved = rows(root / "planning/solver/raw.csv")
    results = []
    for n in ("4", "8", "16"):
        samples = [[float(r["median_us"]) for r in saved if (r["d"],r["n"],r["history"],r["method"]) == ("7",n,"1",m)]
                   for m in ("work","horn")]
        assert all(len(a)==10 for a in samples)
        u,h = map(median,samples)
        results.append([int(n), round(u,3), round(h,3), round(100*(1-u/h),1)])
    print("5a (candidates, queue us, Horn us, reduction %)", results, flush=True)
    assert [r[-1] for r in results] == [98.7,96.4,81.9]
    return results


def remaining_tables(root, exp, routing):
    timing = json.loads((exp / "timing/independent_results.json").read_text(encoding="utf-8"))
    policies = {x["rule"]: x for x in timing["outcomes"] if x["D"]==16 and x["cohort"]=="fresh"}
    depths = [int(x["certificate_depth"]) for x in rows(exp / "r93-scheduling/conditions.csv")
              if x["cohort"]=="fresh" and x["certificate_depth"]]
    full, two = len(depths), sum(d<=2 for d in depths)
    timing_cells = []
    for rule, early in zip(("immediate_U", "wait_until_deadline", "full_defer", "prefix", "two_prefix", "full_prefix"),
                          (None,None,full,None,two,full)):
        x = policies[rule]
        timing_cells.append([round(x["mean_ticks"],3), early, x["admissions"], x["before_first"], x["ready"]])
    assert timing_cells == [[0,None,3783,716,768],[10.922,None,3784,0,0],[.224,752,3784,704,752],
                            [8.922,None,3784,0,768],[.19,750,3784,702,768],[.182,752,3784,704,768]]
    print("Archived JSON timing projection (Supplement II-B)", timing_cells)
    edits = json.loads((exp / "r98-neighborhood/radius-results.json").read_text(encoding="utf-8"))["alter"]
    edits_cells = []
    for radius, cohort in product(("one","multi"), ("fresh","holdout")):
        a,b = (edits[f"{cohort}_all_{radius}_r{i}"] for i in [1,2])
        assert (a["n"],a["u_kept"]) == (b["n"],b["u_kept"])
        edits_cells.append([a["n"],a["control_kept"],b["control_kept"],a["u_kept"]])
    assert edits_cells == [[9179,2980,2978,2978],[2821,950,950,950],
                           [90300,23134,23462,23507],[29330,8295,8387,8400]]
    print("S6", edits_cells)
    trajectory = rows(root / "planning/experiments/r53-sensitivity/capacity-by-trace.csv")
    methods = ("uniform","common_if_possible","check_then_revert","1","2","protected")
    plan = []
    for method in methods:
        data = []
        for cap in ("16","0"):
            target = [x for x in trajectory if x["cap"]==cap and x["method"]==method]
            assert len(target)==198 and sum(int(x["n"]) for x in target)==5389
            data.extend(sum(int(x[k]) for x in target) for k in ("keep","cost"))
        plan.append(data)
    assert plan == [[2334,6594,2647,6346],[2430,6520,2791,6226],[2488,6491,2858,6188],
                    [2534,6466,2886,6145],[2573,6469,2920,6143],[2573,6469,2920,6143]]
    print("V", plan)
    example = json.loads((exp / "r61-audit/rounds.json").read_text(encoding="utf-8"))["additional_example"]
    masks = example["sync_and_lexicographic_in_place"]
    assert masks == [["DF","ABC","ABE","ABF"],["D","ABC","ABE","ABF"],
                     ["D","ABC","BE","ABF"],["D","BC","BE","ABF"]]
    assert example["first_valid_in_place_pass_over_120x24_orders"] == {"1":960,"2":1440,"3":480}
    print("S1", masks)
    full_space = json.loads((exp / "r65-certificate/whole_space.json").read_text(encoding="utf-8"))
    s2 = []
    for history, view in product(("empty","prior"), ("own","linked")):
        x = full_space[history+"-"+view]
        matched = [r for r in routing.conditions if r["archive"] == history and r["view"]==view]
        assert len(matched)==192 and sum(int(r["eligible_total"]) for r in matched)==401
        s2.append([x["structural"],x["beyond_simple"],x["inconclusive_but_U_complete"],
                   x["other_mask_needed"],x["conflict"]] +
                  [sum(int(r[k]) for r in matched) for k in ("covers_F","stays_U","stays_F")])
    assert s2 == [[42,146,0,0,4,99,900,866],[72,116,0,0,4,103,962,932],
                  [42,146,0,2,2,100,677,657],[72,116,1,1,2,94,783,763]]
    print("S2", s2)
    post = defaultdict(Counter)
    for r in rows(root / "coverage/delivery.csv"):
        if int(r["epoch"]) > 0:
            key = tuple(r[k] for k in ("signing","backend","phase","fixture","selector"))
            post[key].update({k:int(r[k]) for k in ("setups","moves","bytes")})
    fixtures = ("u","v","edge","all","u-then-v")
    expected = [[(1,1),(1,1),(0,0),(1,2),(1,2)],[(0,0),(0,0),(1,1),(1,1),(0,0)]]
    for key, c in post.items():
        sign, backend, phase, f, method = key
        is_exact = method in ("Fixed Scan","Exact")
        i = fixtures.index(f)
        assert (c["setups"],c["moves"]) == expected[is_exact][i]
        if not is_exact and backend=="py_evm":
            other = "Exact" if method=="Greatest Masks" else "Fixed Scan"
            delta = c["bytes"]-post[sign,backend,phase,f,other]["bytes"]
            assert delta == ([8250,8250,-8250,0,13369] if sign=="shared" else [5726,5726,-5726,0,8321])[i]
    assert len(post) == 400
    print("S4", len(post), "post-launch groups checked")
    sys.path.insert(0, str(root / "native/s5"))
    import credential_table
    controls = credential_table.table()
    print("S5", controls)
    assert controls == {
        "ReQAC": {"ms": [53.11, 51.05, 57.66], "facts": [0, 0, 0]},
        "Coconut": {"ms": [6.10, 5.48, 7.23], "facts": [6.5, 2, 8]},
        "BBS": {"ms": [227.50, 212.59, 251.20], "facts": [2.5, 1, 6]},
        "zk-creds": {"ms": [59.54, 54.52, 66.86], "facts": [0, 0, 0]},
        "Macaroons": {"ms": [0.083, 0.079, 0.155], "facts": [8, 8, 8]},
    }


def main():
    if not __debug__:
        raise RuntimeError("Run with assertions enabled.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Output of reproduce.py all --output")
    root = parser.parse_args().directory.resolve()
    exp = root / "coverage/experiments"
    for name in ("r64-selection", "r78-review-audit", "r85-certificate"):
        sys.path.insert(0, str(exp / name))
    import selection
    import continuation
    import certificate

    assert len(continuation.conditions) == 768
    remaining_tables(root, exp, continuation)
    speed(root)
    scale(exp, certificate)
    retention(selection, continuation)
    strata(exp, selection)
    print("Tables I, IV, V, S1–S6 and the archived JSON timing projection verified.")


if __name__ == "__main__":
    main()
