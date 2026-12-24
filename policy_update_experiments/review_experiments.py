"""Recheck the R132 experiment comparisons using only the public measurement archives.
Run: python review_experiments.py PATH_TO_REPO [OUTPUT_DIRECTORY]
Read-only inputs. Outputs are three descriptive CSVs. No new benchmark runs.
"""
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile
import csv, hashlib, io, sys

repo = Path(sys.argv[1])
out = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parent
out.mkdir(exist_ok=True, parents=True)
expected = {
    'coverage.zip': '49d6b4c660d23ef1605f143e0e07a14efd4290741ea972ce1e634c9cde2a4f07',
    'planning.zip': 'd3c9ca5371bf3872089f268e49126b553a49e7b7ab795d7da3607bfe3d9ee736',
}
for name, sha in expected.items():
    if hashlib.sha256((repo / name).read_bytes()).hexdigest() != sha:
        raise ValueError('R132 data version mismatch: ' + name)

def read(zipname, member):
    with ZipFile(repo / zipname) as z:
        return list(csv.DictReader(io.StringIO(z.read(member).decode('utf-8-sig'))))

def write(name, rows):
    with (out / name).open('w', newline='', encoding='utf-8-sig') as fp:
        w = csv.DictWriter(fp, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def key(row):
    return (row['case'], row['archive'], row['view'])

# Fixed-list retention experiment. Count each schedule once by summing four
# matched archive/view conditions, with a shared eligibility denominator.
paired = read('coverage.zip', 'experiments/r78-review-audit/reassign.csv')
placements = read('coverage.zip', 'experiments/r100-submission-audit/placement.csv')
arms = read('coverage.zip', 'experiments/r93-scheduling/per_arm.csv')
def index(rows):
    rows = list(rows)
    ix = {key(d):d for d in rows}
    assert len(ix)==len(rows)
    return ix
base, full = [index(r for r in placements if r['cohort']=='fresh' and r['method']==m)
              for m in ('checked_fallback','immediate_U')]
schedules = defaultdict(Counter)
timing = []
for cohort, n in [('fresh',768), ('holdout',256)]:
    t = [r for r in arms if r['deadline']=='16' and r['cohort']==cohort]
    ref = index(r for r in t if r['arm']=='offline_exact')
    assert len(ref)==n
    for arm in ('immediate_U', 'wait_until_deadline', 'two_step_defer', 'full_defer', 'offline_exact'):
        v = index(r for r in t if r['arm']==arm)
        assert v.keys()==ref.keys()
        if arm=='immediate_U' and cohort=='fresh':
            imm=v
        # Ties favor U in the exact selector. Incoming list known to offline_exact.
        total=lambda k:sum(int(r[k]) for r in v.values())
        misses=lambda k:sum(r[k]!=ref[j][k] for j,r in v.items())
        timing.append(dict(cohort=cohort,deadline_ticks=16,method=arm,conditions=n,
            decision_at_tick_zero=sum(r['publish_tick']=='0' for r in v.values()) if arm!='offline_exact' else '',
            mean_decision_tick=round(total('publish_tick')/n,6) if arm!='offline_exact' else '',
            admitted=total('admitted'),eligible_retained=total('eligible_retained'),
            masks_different_from_exact=misses('masks'),
            retained_sets_different_from_exact=misses('retained_holders')))
assert base.keys()==full.keys()==index(paired).keys()==imm.keys()
assert set(Counter(r['case'] for r in paired).values())=={4}
for r in paired:
    k=key(r)
    assert full[k]['eligible_stays']==r['qualified_U']==imm[k]['eligible_retained']
    assert base[k]['eligible_stays']==r['qualified_F']
    g = schedules[r['case']]
    g['conditions']+=1
    g['eligible']+=int(imm[k]['eligible'])
    g['fallback']+=int(r['qualified_F'])
    g['immediate_U']+=int(r['qualified_U'])
    g['ops_fallback']+=int(base[k]['retention_first_cost'])
    g['ops_U']+=int(full[k]['retention_first_cost'])
    g['delta']+=int(r['qualified_U'])-int(r['qualified_F'])
    s = 'empty' if r['all_positive']=='0' else 'distinct' if r['distinct']=='1' else 'repeated'
    assert g.get('stratum',s)==s
    g['stratum']=s
rows = [dict(schedule=k,**v) for k,v in sorted(schedules.items())]
assert len(rows)==192
print('Schedules by net change',sorted(Counter(r['delta'] for r in rows).items()))
for s in ('all','empty','distinct','repeated'):
    print(s,{k:sum(r[k] for r in rows if s=='all' or r['stratum']==s) for k in ('eligible','fallback','immediate_U','ops_fallback','ops_U','delta')})
write('fixed_list_by_schedule.csv',rows)
write('decision_timing_D16.csv',timing)

# Fig. 5(a) only. Compare each point against the fastest measured alternative
# at that size (not a new deployed policy). Exclude unmeasured rows.
solver=read('planning.zip','solver/summary.csv')
from statistics import median
from math import isclose
raw=read('planning.zip','solver/raw.csv')
comparisons=[]
for n in (4,8,16):
    d={r['method']:float(r['median_us']) for r in solver if r['d']=='7' and r['history']=='1' and r['n']==str(n)}
    samples=defaultdict(dict)
    for r in raw:
        if (r['d'],r['n'],r['history'])!=('7',str(n),'1'):
            continue
        assert int(r['different'])==0
        samples[r['seed']][r['method']]=float(r['median_us'])
    assert len(samples)==10 and all(set(s)==set(d) for s in samples.values())
    assert all(isclose(d[m], median(s[m] for s in samples.values())) for m in d)
    wins=sum(s['work']<min(t for k,t in s.items() if k!='work') for s in samples.values())
    q=d.pop('work')
    alt=min(d,key=d.get)
    comparisons.append(dict(candidates=n,facts=7,history=1,queue_us=q,
        **{x+'_us':d.get(x,'') for x in ('scan','two','horn','z3')},fastest_alternative=alt,queue_fastest_seeds=wins,total_seeds=len(samples),
        reduction_vs_fastest_alternative_pct=round(100*(1-q/d[alt]),2),
        reduction_vs_explicit_horn_pct=round(100*(1-q/d['horn']),2)))
write('solver_matched_medians.csv',comparisons)

