"""Validate all local activation pairs and summarize by original schedule.
Use only the recorded times for scoring. No independence assumption on the four
conditions within each schedule. Percentile intervals resample whole schedules.
"""
import argparse,csv,math,json,sys,statistics,random,hashlib
from collections import defaultdict,Counter
from pathlib import Path
from paired_data import data
def quant(vals,q): return sorted(vals)[math.ceil(len(vals)*q)-1]
repo,root=map(Path,sys.argv[1:3])
meta=json.loads((root/'platform.json').read_text())
assert meta['warmups']==8 and meta['tick_ns']==20_000_000 and meta['seed']==133
prepared={(c['case'],c['archive'],c['view']):(c,b,ts,active) for _,c,b,_,r,ts,active in data(repo,('holdout',))}
keys=list(prepared)
random.Random(133).shuffle(keys)
assert len(keys)==256
table={}
results={}
for name in ['sqlite','py_evm']:
    fn=root/(name+'.csv')
    entries=list(csv.DictReader(fn.open()))
    print(name,len(entries),flush=True)
    assert len(entries)==512
    groups=defaultdict(dict)
    for i,d in enumerate(entries):
        pair=i//2
        arm=d['arm']
        assert i+8==int(d['slot']) and int(d['pair'])==pair
        assert arm==('cert','eighth')[(i+pair)%2]
        key=d['case'],d['archive'],d['view']
        c,b,ts,active=prepared[key]
        assert keys[pair]==key and int(d['selected_mask'])==int(c['exact_masks'].split()[active])
        assert int(d['admitted'])==int(c['list_optimum'])
        tick=meta['tick_ns']
        assert int(d['certified'])==(arm=='cert' and b.depth is not None)
        assert min(ts.values())==int(d['first']) and max(ts.values())==int(d['last']) and c['close_tick']==d['close']
        if not int(d['certified']): assert int(d['decision_ns'])>=max(ts.values())*tick
        assert int(d['verified_first_qualification_ns'])>0
        assert int(d['ready_ns'])>=int(d['decision_ns'])+int(d['install_ns'])
        assert (int(d['ready_ns'])<int(d['first'])*tick)==int(d['before_first'])
        assert (int(d['ready_ns'])<=int(d['close'])*tick)==int(d['by_close'])
        groups[key][arm]=d
    assert set(groups)==set(prepared) and all(len(t)==2 for t in groups.values())
    stats={}
    for arm in ('cert','eighth'):
        rows=[d[arm] for d in groups.values()]
        val=lambda k:[int(d[k]) for d in rows]
        stats[arm]={k:sum(val(k)) for k in ('admitted','before_first','by_close','certified')}
        assert stats[arm]['admitted']==1314
        assert stats[arm]['certified']==(247 if arm=='cert' else 0)
        for field in ('install_ns','decision_ns','ready_ns'):
            stats[arm][field[:-3]+'_median_ms']=round(statistics.median(val(field))/1e6,4)
            stats[arm][field[:-3]+'_p95_ms']=round(quant(val(field),.95)/1e6,4)
        table[name[0]+arm[0].upper()+'1']=stats[arm]['before_first']
        table[name[0]+arm[0].upper()+'2']=stats[arm]['by_close']
    for field in ('before_first','by_close'):
        effects=Counter()
        for k,p in groups.items():
            effects[k[0]]+=int(p['cert'][field])-int(p['eighth'][field])
        assert len(effects)==64
        rng=random.Random(133)
        vals=[effects[k] for k in sorted(effects)]
        boot=[100*sum(rng.choices(vals,k=64))/256 for _ in range(10000)]
        stats[field+'_gain_pp']=[100*sum(vals)/256,quant(boot,.025),quant(boot,.975)]
        stats[field+'_discordant']=[sum(int(p['cert'][field])-int(p['eighth'][field])==a for p in groups.values()) for a in [1,-1]]
    stats['digest']=hashlib.sha256(fn.read_bytes()).hexdigest()
    results[name]=stats
    print(name,stats,flush=True)
(root.parent/'native_summary.json').write_text(json.dumps({'table':table,'summary':results},indent=2)+'\n')

