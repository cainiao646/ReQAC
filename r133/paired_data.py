"""Load the pre-existing, public R93 selector for the fixed R132 data revision."""
import csv,hashlib,sys,json,io
from pathlib import Path
from zipfile import ZipFile


def getrepo(repo):
    file=repo/'coverage.zip'
    assert hashlib.sha256(file.read_bytes()).hexdigest()=='49d6b4c660d23ef1605f143e0e07a14efd4290741ea972ce1e634c9cde2a4f07'
    with ZipFile(file) as z:
        def get(n):return z.read('experiments/'+n)
        def r93(n):return get('r93-scheduling/'+n)
        temp=Path(__file__).resolve().parent/'selector_r93'
        temp.mkdir(exist_ok=True)
        for f in ('replay.py','holdout.py','INPUT-SHA256SUMS.txt'):
            if not (temp/f).exists(): (temp/f).write_bytes(r93(f))
            assert (temp/f).read_bytes()==r93(f)
        sys.path.insert(0,str(temp))
        import replay
        sys.path.pop(0)
        cfg=json.loads(r93('config.json'))
        before={r['case']:r for r in json.loads(get('r64-selection/prepublication.json'))+json.loads(r93('holdout_prepublication.json'))}
        later={r['case']:r for r in json.loads(get('r64-selection/later.json'))+json.loads(r93('holdout_later.json'))}
        conditions=list(csv.DictReader(io.StringIO(r93('conditions.csv').decode('utf-8-sig'))))
        times={}
        for f in ('arrivals.csv','holdout_arrivals.csv'):
            for row in csv.DictReader(io.StringIO(r93(f).decode('utf-8-sig'))):
                times.setdefault(row['case'],{})[int(row['holder'])]=int(row['request_tick'])
    return replay,cfg,before,later,conditions,times

def data(repo, cohorts=('fresh','holdout')):
    replay,cfg,pre,post,conditions,ts=getrepo(repo)
    for c in conditions:
        if c['cohort'] not in cohorts:continue
        case=c['case']
        pr=pre[case]
        b=replay.Condition.build(pr,c['archive'],c['view'],cfg)
        assert str(b.depth if b.depth is not None else '')==c['certificate_depth']
        assert replay.vector(b.greatest)==c['U_masks']
        r=dict(post[case]['requests'])
        ticks=ts[case]
        assert len(ticks)==len(r)==8 and replay.vector(ticks[h] for h in sorted(r))==c['request_ticks']
        assert max(ticks.values())<int(c['close_tick'])<=16
        old=tuple(pr['old']) if c['archive']=='prior' else ()
        args=(b.bases,b.greatest,replay.tie_classes(b.bases,b.roster,b.view),old,replay.tie_classes(old,b.roster,b.view))
        yield replay,c,b,args,r,ticks,post[case]['active']

