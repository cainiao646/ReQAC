"""Counterfactual replay. No wall clock is measured in this script.
Each held-out mask's 30 warm costs are scored against a p95 budget calculated
on the other three masks, never against a per-trial clairvoyant cutoff.
"""
from pathlib import Path
from zipfile import ZipFile
from paired_data import data
from collections import defaultdict
from bisect import bisect_left,bisect_right
from hashlib import sha256
import sys,json,csv
repo=Path(sys.argv[1])
out=Path(sys.argv[2])
native=repo/'native.zip'
assert sha256(native.read_bytes()).hexdigest()=='81bf6bbcb8ded7ee6f9246b1349b8622b1cb21d14d8109a5385da0ea43eaa122'
with ZipFile(native) as z:
    cells=[c for c in json.loads(z.read('install/native_install.json'))['cells'] if c['mode']=='warm']
folds=[]
for c in cells:
    for mask in (1,3,15,255):
        train,test=[],[]
        for r in c['rows']:(test if r['mask']==mask else train).append(r['selection_to_readback_ns'])
        assert len(train)==90 and len(test)==30
        folds.append((c['backend'],mask,sorted(train)[85],sorted(test)))
stats=defaultdict(lambda:[0]*7)
check=defaultdict(int)
for module,c,b,args,r,ticks,active in data(repo):
    group=c['cohort']
    first=min(ticks.values());last=max(ticks.values());close=int(c['close_tick'])
    cert=b.depth is not None
    two=cert and b.depth<=2
    # No method may read post-cutoff requests during selection.
    choices={0:b.greatest}
    def pick(k):
        k=max(t for t in [0,*ticks.values()] if t<=k)
        if k not in choices:
            prefix={h:v for h,v in r.items() if ticks[h]<=k}
            choices[k]=b.choose_exact(prefix)[0]
        return choices[k]
    total={0:int(c['U_admitted'])}
    def score(k):
        k=max(t for t in [0,*ticks.values()] if t<=k)
        if k not in total:
            total[k]=len(b.admit(pick(k),r))
        return total[k]
    assert score(last)==int(c['list_optimum'])
    assert module.vector(pick(last))==c['exact_masks']
    if cert: assert pick(last)==b.greatest
    # Reproduce the original JSON p95 comparison from its pinned clock.
    for arm,k in [('prefix',close-2),('cert_prefix',0 if cert else close-2)]:
        check[group,arm,'adm']+=score(k)
        check[group,arm,'before']+=int(k+1.5579<first)
        check[group,arm,'tick']+=k
    for backend,mask,p95,costs in folds:
        for t in (1,2,5,10,20,50,100,200):
            tick=t*1000000
            for ms in (0,1,5):
                compute=ms*1000000
                # Close is announced in advance. A request at k is included.
                k=max(0,min(16,(close*tick-p95-compute)//tick))
                if cert: assert pick(k)==b.greatest
                for arm,j in (('immediate_U',0),('eighth',last),('cert_eighth',0 if cert else last),
                              ('prefix',k),('cert_prefix',0 if cert else k),('two_prefix',0 if two else k)):
                    a=stats[group,backend,t,ms,arm]
                    n=len(costs)
                    a[0]+=n
                    a[1]+=bisect_left(costs,(first-j)*tick-compute)
                    ready=bisect_right(costs,(close-j)*tick-compute)
                    a[2]+=ready
                    a[3]+=score(j)*n
                    a[4]+=score(j)*ready
                    a[5]+=j*n
                    a[6]+=int(j==0)*n
for g,base,early,admitted in [('fresh',0,704,3784),('holdout',0,227,1314)]:
    assert check[g,'prefix','adm']==check[g,'cert_prefix','adm']==admitted
    assert check[g,'prefix','before']==base and check[g,'cert_prefix','before']==early
print('Reproduced JSON prefix benchmark',dict(check))
with (out/'paired_sensitivity.csv').open('w',newline='') as f:
    w=csv.writer(f)
    w.writerow(('cohort','backend','tick_ms','compute_ms','arm','crossed_pairs','before_first','by_close','before_pct','close_pct','total_admitted_per_replay','admitted_ready_by_close_per_replay','mean_tick','pct_t0'))
    for k,a in sorted(stats.items()):
        group,backend,t,ms,arm=k
        n,before,ready,adm,serv,ticks,zero=a
        assert n==120*(768 if group=='fresh' else 256)
        if arm in ('prefix','eighth'):
            comp=stats[group,backend,t,ms,'cert_'+arm]
            assert comp[3]==adm and comp[1]>=before and comp[2]>=ready
        w.writerow([*k,n,before,ready,round(100*before/n,5),round(100*ready/n,5),adm/120,round(serv/120,5),round(ticks/n,5),round(100*zero/n,5)])
with (out/'training_p95.csv').open('w',newline='') as f:
    w=csv.writer(f); w.writerow(['backend','held_out_mask','training_p95_ns'])
    for be,m,d,_ in folds:w.writerow([be,m,d])

