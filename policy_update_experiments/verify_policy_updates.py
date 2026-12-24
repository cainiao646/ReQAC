"""Verify recorded policy-update experiments and recompute their summaries."""
import csv, json, hashlib, shutil, subprocess, sys, uuid
from pathlib import Path
if not __debug__:
    raise SystemExit("enable Python assertions")
rep=Path(sys.argv[1]).resolve()
here=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(p):
    with p.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))
for ln in (here/'SHA256SUMS').read_text(encoding='utf8').splitlines():
    digest,filename=ln.split('  ',1)
    assert sha(here/filename)==digest,filename
def verify(work):
    work.mkdir(parents=True,exist_ok=False)
    for fn in here.glob('*.py'):shutil.copy2(fn,work/fn.name)
    for name in ['holdout-20ms','holdout-prefix-20ms']:shutil.copytree(here/name,work/name)
    for program,output in [('review_experiments','.'),('check_paired_native','holdout-20ms'),('check_native_prefix','holdout-prefix-20ms'),('budget_replay','.')]:
        run=subprocess.run([sys.executable,'-B',program+'.py',str(rep),output],cwd=work,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
        if run.returncode:
            print(run.stdout)
            raise RuntimeError(program)
        print('OK',program,flush=True)
    for filename in ['solver_matched_medians.csv','fixed_list_by_schedule.csv','decision_timing_D16.csv','paired_sensitivity.csv','training_p95.csv']:
        assert rows(work/filename)==rows(here/filename),filename
    for filename in ('native_summary.json','prefix_summary.json'):
        assert json.loads((work/filename).read_text())==json.loads((here/filename).read_text())
    table=json.loads((work/'native_summary.json').read_text())['table']|json.loads((work/'prefix_summary.json').read_text())['table']
    assert table==dict(sE1=0,sC1=238,sE2=168,sC2=253,pE1=0,pC1=97,pE2=0,pC2=137,sP1=0,sB1=247,sP2=256,sB2=256,pP1=35,pB1=191,pP2=249,pB2=250)
    timing=rows(work/'decision_timing_D16.csv')
    for row in timing:
        if row['method'] in ('full_defer','two_step_defer','wait_until_deadline'):
            assert row['masks_different_from_exact']==row['retained_sets_different_from_exact']=='0'
    retention=rows(work/'fixed_list_by_schedule.csv')
    assert len(retention)==192
    assert [sum(int(o[k]) for o in retention) for k in ('eligible','fallback','immediate_U','ops_fallback','ops_U','delta')]==[1604,441,481,2283,2283,40]
    assert [sum(int(o['delta'])>0 for o in retention),sum(int(o['delta'])<0 for o in retention)]==[21,1]
    assert sum(int(o['delta']) for o in retention if o['stratum']=='empty')==34
    solvers=rows(work/'solver_matched_medians.csv')
    assert [float(x['reduction_vs_fastest_alternative_pct']) for x in solvers]==[54.18,81.46,81.94]
    assert sum(int(x['queue_fastest_seeds']) for x in solvers)==29
    sensitivity=rows(work/'paired_sensitivity.csv')
    assert len(sensitivity)==2*2*8*3*6
    test={(r['backend'],r['arm'],r['tick_ms']):r for r in sensitivity if r['compute_ms']=='1' and r['cohort']=='fresh'}
    for backend,res in [('sqlite',[98.3,99.1]),('py_evm',[87.6,89.5])]:
        assert [round(float(test[backend,arm,'20']['close_pct']),1) for arm in ('prefix','cert_prefix')]==res
        assert all(float(test[backend,arm,'1']['pct_t0'])==100 for arm in ('prefix','cert_prefix'))
work=Path(sys.argv[2]).resolve() if len(sys.argv)>2 else Path.cwd()/('recomputed-'+uuid.uuid4().hex[:8])
verify(work)
print('Recomputed files:',work)
print('PASS 2048 measured activations, 1024 matched pairs, 1152 projected cells, 192 grouped schedules, 30 solver pairs')

