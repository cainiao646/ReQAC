"""Check every held-out prefix, choice, deadline and schedule-level paired difference."""
import csv,math,json,sys,statistics,random,hashlib
from collections import defaultdict,Counter
from pathlib import Path
from paired_data import data
from zipfile import ZipFile

def quant(vals,q): return sorted(vals)[math.ceil(len(vals)*q)-1]
repo,root=map(Path,sys.argv[1:3])
meta=json.loads((root/'platform.json').read_text())
assert meta['warmups']==8 and meta['tick_ns']==20_000_000 and meta['seed']==134
assert meta['allowance_ns']==1_000_000
assert hashlib.sha256((repo/'native.zip').read_bytes()).hexdigest()=='81bf6bbcb8ded7ee6f9246b1349b8622b1cb21d14d8109a5385da0ea43eaa122'
with ZipFile(repo/'native.zip') as z:
    budgets={c['backend']:quant([int(r['selection_to_readback_ns']) for r in c['rows']],.95) for c in json.loads(z.read('install/native_install.json'))['cells'] if c['mode']=='warm'}
assert meta['p95_ns']==budgets=={'sqlite':22077670,'py_evm':152223077}
prepared={(c['case'],c['archive'],c['view']):(c,b,ts,active,r,m) for m,c,b,_,r,ts,active in data(repo,('holdout',))}
keys=list(prepared)
random.Random(134).shuffle(keys)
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
        assert arm==('cert','prefix')[(i+pair)%2]
        key=d['case'],d['archive'],d['view']
        c,b,ts,active,r,m=prepared[key]
        assert keys[pair]==key
        tick=meta['tick_ns']
        assert int(d['certified'])==(arm=='cert' and b.depth is not None)
        assert min(ts.values())==int(d['first']) and max(ts.values())==int(d['last']) and c['close_tick']==d['close']
        k=max(0,int(c['close_tick'])-math.ceil((budgets[name]+meta['allowance_ns'])/tick))
        assert k==int(d['cutoff'])<=int(d['last'])
        stop=0 if int(d['certified']) else k
        prefix={h:r[h] for h in r if ts[h]<=stop}
        masks=b.choose_exact(prefix)[0] if prefix else b.greatest
        assert m.vector(masks)==d['masks'] and int(d['selected_mask'])==masks[active]
        assert len(b.admit(masks,r))==int(d['admitted'])<=int(c['list_optimum'])
        assert int(d['decision_ns'])>=stop*tick
        assert int(d['verified_first_qualification_ns'])>0
        assert int(d['ready_ns'])>=int(d['decision_ns'])+int(d['install_ns'])
        assert (int(d['ready_ns'])<int(d['first'])*tick)==int(d['before_first'])
        assert (int(d['ready_ns'])<=int(d['close'])*tick)==int(d['by_close'])
        groups[key][arm]=d
    assert set(groups)==set(prepared) and all(len(t)==2 for t in groups.values())
    assert all(v['cert']['masks']==v['prefix']['masks'] for v in groups.values())
    stats={}
    for arm in ('cert','prefix'):
        rows=[d[arm] for d in groups.values()]
        val=lambda k:[int(d[k]) for d in rows]
        stats[arm]={k:sum(val(k)) for k in ('admitted','before_first','by_close','certified')}
        assert stats[arm]['admitted']==1314
        assert stats[arm]['certified']==(247 if arm=='cert' else 0)
        for field in ('install_ns','decision_ns','ready_ns'):
            stats[arm][field+'_median_ms']=round(statistics.median(val(field))/1e6,4)
            stats[arm][field+'_p95_ms']=round(quant(val(field),.95)/1e6,4)
        table[name[0]+('B' if arm=='cert' else 'P')+'1']=stats[arm]['before_first']
        table[name[0]+('B' if arm=='cert' else 'P')+'2']=stats[arm]['by_close']
    for field in ('before_first','by_close'):
        effects=Counter()
        for k,p in groups.items():
            effects[k[0]]+=int(p['cert'][field])-int(p['prefix'][field])
        assert len(effects)==64
        rng=random.Random(133)
        vals=[effects[k] for k in sorted(effects)]
        boot=[100*sum(rng.choices(vals,k=64))/256 for _ in range(10000)]
        stats[field+'_gain_pp']=[100*sum(vals)/256,quant(boot,.025),quant(boot,.975)]
        stats[field+'_discordant']=[sum(int(p['cert'][field])-int(p['prefix'][field])==a for p in groups.values()) for a in [1,-1]]
    stats['digest']=hashlib.sha256(fn.read_bytes()).hexdigest()
    results[name]=stats
    print(name,stats,flush=True)
(root.parent/'prefix_summary.json').write_text(json.dumps({'table':table,'summary':results},indent=2)+'\n')

