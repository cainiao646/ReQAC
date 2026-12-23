"""Reconstruct retention before scoring eligibility, then measure inference depth."""
import csv, io, json, random
from collections import Counter, defaultdict
from pathlib import Path
from functools import reduce
from operator import or_

out = Path(__file__).resolve().parent
def read(name):
    return (out.parent / name).read_text(encoding="utf-8-sig")
def table(p):return list(csv.DictReader(io.StringIO(read(p))))
def save(p,rows):
    with (out/p).open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def key(a):return a["case"],a["archive"],a["view"]
def num(xs):return set(map(int,xs.split()))
report={"placement":{},"depth":{}}
# A different objective on the identical 8 pending renewals. Under the stated
# unit prices a partial split costs 3. Moving everyone costs 2, keeping all 1.
# The recorded routing maximizes the number retained, so it also tells us
# whether all 8 fit. This re-scoring does not rerun the rolling planner.
schedules={r["case"]:r for f in ("r64-selection/prepublication.json","r93-scheduling/holdout_prepublication.json") for r in json.loads(read(f))}
later={r["case"]:r for f in ("r64-selection/later.json","r93-scheduling/holdout_later.json") for r in json.loads(read(f))}
raw=table("r93-scheduling/per_arm.csv")
config=json.loads(read("r93-scheduling/config.json"))
F={key(r):r for r in table("r78-review-audit/reassign.csv")}
rows=[]
assert config["fresh_capacity"]>=8
for a in raw:
    if a["deadline"]!="16" or a["cohort"] not in ("fresh","holdout") or a['arm'] not in ('immediate_U','full_defer'): continue
    c=a["case"]; menu=schedules[c]["menu"]; req=dict(later[c]["requests"])
    assert set(req)==set(range(len(schedules[c]["roster"])))==set(range(8))
    rule=menu[later[c]['active']]
    eligible={h for h,y in req.items() if y&rule==rule}
    keep=num(a["retained_holders"])
    assert len(keep)==int(a["retained"]) and len(eligible&keep)==int(a["eligible_retained"])
    assert keep.isdisjoint(num(a["moved_holders"])) and keep|num(a["moved_holders"])==set(req)
    options={a["arm"]:keep}
    if a["arm"]=="immediate_U" and a["cohort"]=="fresh":
        b=F[key(a)]
        assert keep==num(b["retained_U"])
        options["checked_fallback"]=num(b["retained_F"])
        assert len(options["checked_fallback"]&eligible)==int(b["qualified_F"])
    for method,k in options.items():
        n=len(k); full=n==8
        rows.append(dict(cohort=a["cohort"],case=c,archive=a["archive"],view=a["view"],method=method,retained=n,
            eligible_stays=len(k&eligible),fresh_setups=int(not full),split=int(0<n<8),retention_first_cost=int(n>0)+2*int(not full),
            cost_first_stays=8*int(full),cost_first_eligible=len(eligible)*int(full),minimum_cost=1 if full else 2))
save("placement.csv",rows)
for pair in sorted({(r["cohort"],r["method"]) for r in rows}):
    subset=[r for r in rows if (r["cohort"],r["method"])==pair]
    s={k:sum(r[k] for r in subset) for k in list(rows[0])[5:]}
    s["conditions"]=len(subset);s["distribution"]=dict(sorted(Counter(r["retained"] for r in subset).items()))
    assert s['retention_first_cost']-s['minimum_cost']==s['split']
    report['placement']['/'.join(pair)]=s
# Recreate stress menus in the exact generation order defined in r85.
# Compute synchronous fixed points directly from class masks. Also saturate
# just the prior implications between rounds that activate current classes.
def join(vals):return reduce(or_,vals,0)
def groups(terms,seen):
    d=defaultdict(list)
    for i,x in enumerate(terms):d[tuple(p&x==x for p in seen)].append(i)
    return [g for g in d.values() if len(g)>1]
def specimen(r):
    if r['cohort'].startswith('frozen'):
        a=schedules[r["case"]]
        return a["menu"],a["roster"],[a['old']] if r['archive_length'] else []
    rng=random.Random(77243+int(r["case"]))
    def draw(k):return sum(1<<bit for bit in rng.sample(range(r['facts']),k))
    def menu():
        ms=[]
        while len(ms)<r['candidates']:
            x=draw(rng.randint(1,3))
            if x not in ms:ms.append(x)
        return ms
    roster=[draw(r['facts']//2) for _ in range(r['observers'])]
    return menu(),roster,[menu() for _ in range(r['archive_length'])]
def advance(x,rules):return x|join(v for k,v in rules.items() if k&x==k)
def saturate(x,rules):
    while (v:=advance(x,rules))!=x:x=v
    return x
def depth(x,goal,rules,old):
    steps=0
    while x&goal!=goal:
        y=saturate(advance(x,rules),old) if old else advance(x,rules)
        if y==x:return -1
        steps+=1;x=y
    return steps
def verify(r):
    B,A,old=specimen(r);U=r["masks"];plain=alt=0;simple=1
    assert all(m&b==b and all((p&m==m)==(p&b==b) for p in A) for m,b in zip(U,B))
    for h,p in enumerate(A):
        profiles=(p,) if r['view']=='own' else (p,A[(h+1)%len(A)])
        G=groups(B,profiles)
        if len(G)<=1:continue
        simple=0
        hist=defaultdict(int);current=defaultdict(int)
        for L in old:
            for g in groups(L,profiles):
                y=join(L[j] for j in g)
                for j in g:hist[L[j]]|=y
        for g in G:
            y=join(B[j] for j in g)
            for j in g:current[U[j]]|=y
        allrules=defaultdict(int,hist)
        for k,v in current.items():allrules[k]|=v
        for g in G:
            goal=join(U[j] for j in g)
            for j in g:
                x=U[j]
                a=depth(x,goal,allrules,None)
                b=depth(saturate(x,hist),goal,current,hist)
                assert (a<0)==(b<0)
                if a<0:return -1,-1,simple
                assert b<=len(G) and (old or a==b)
                plain=max(plain,a);alt=max(alt,b)
    return plain,alt,simple
res=[]
for line in read("r85-certificate/raw.jsonl").splitlines():
    r=json.loads(line); a,b,s=verify(r);assert (a>=0)==r["passed"]
    x,roster,_=specimen(r)
    lists=[tuple(i for i,y in enumerate(roster) if y&m==m) for m in x]
    res.append(dict(cohort="scale" if r['cohort'].startswith('stress') else "main",group=r['cohort'],case=r["case"],view=r["view"],archive_length=r["archive_length"],
        nonempty_distinct=int(all(lists) and len(set(lists))==len(lists)),simple=s,synchronous_depth=a,with_archive_closure_depth=b))
save("depth.csv",res)
for name in ["main","scale"]+sorted({r["group"] for r in res}):
    subset=[r for r in res if name in (r["cohort"],r["group"])]
    report["depth"][name]=dict(n=len(subset),simple=sum(r['simple'] for r in subset),
        two_steps=sum(0<=r["synchronous_depth"]<=2 for r in subset),
        two_with_archive_closure=sum(0<=r["with_archive_closure_depth"]<=2 for r in subset),
        full=sum(r["synchronous_depth"]>=0 for r in subset),
        added_seeds=len(set(r['case'] for r in subset if r['synchronous_depth']>2)),
        distinct=[sum(r["nonempty_distinct"] and 0<=r["synchronous_depth"]<=m for r in subset) for m in (2,1000)])
for c,expect in [("scale",(400,325,388)),("main",(768,750,752))]:
    t=report["depth"][c];assert (t["n"],t["two_steps"],t["full"])==expect

print(json.dumps(report,indent=2))
