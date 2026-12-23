"""Counterfactual label admission for fixed schedules. All input data are synthetic or derived."""
from pathlib import Path
import json
from itertools import combinations
from collections import Counter,defaultdict
HERE=Path(__file__).resolve().parent
CORE=HERE
data=json.loads((CORE/'schedules.json').read_text())
orig=json.loads((CORE/'archive_windows.json').read_text())
def yes(x,m):
    return x is not None and x&m==m

def result(x, tag, weights, menu):
    profile=x|(tag<<7)
    accept=sum(w for k,w in enumerate(weights) if not profile&(1<<k))==0
    return tuple(accept and yes(x,m) for m in menu)

def slot(epoch, ids, guard, trace):
    roster,menu,_=trace["epochs"][epoch]
    signature=[tuple(yes(x,m) for x in roster) for m in menu]
    views=[(i,j,sum(s)==sum(t),s==t) for (i,s),(j,t) in combinations(enumerate(signature),2)]
    return epoch,ids,guard,menu,signature,views

def analyze():
    totals=defaultdict(Counter)
    tracelevel=Counter()
    all_ids=defaultdict(set)
    examples=[]
    for trace in data:
        origin=trace["source"]
        counter=totals[origin]
        counter["histories"]+=1
        seen=set()
        for domain_no,domain in enumerate(trace["domains"]):
            slots=[slot(*branch, trace) for branch in domain["branches"]]
            for v,(h,f,tag,t) in enumerate(domain["versions"]):
                earlier=[row for row in slots if row[0]<t]
                if not earlier: continue
                counter["successor_issues"]+=1
                counter["tag_one"]+=tag
                blocked=set()
                lost_zero=False
                lost_at_issue=False
                lost_designated=False
                failed_ties_now=set()
                failed_ties_later=set()
                current_slots=0
                current_answers=[]
                for epoch,ids,w,menu,sig,views in slots:
                    a,b=[result(f,k,w,menu) for k in (tag,1-tag)]
                    if v in ids:
                        assert a==tuple(s[h] for s in sig)
                        lost_zero |= (tag==1 and a!=b)
                        lost_designated |= a!=b
                        if epoch==t:
                            current_slots+=1
                            lost_at_issue |= a!=b
                            current_answers.append(dict(menu=menu,designated=a,other=b))
                    if epoch>=t:
                        failures=failed_ties_now if epoch==t else failed_ties_later
                        for i,j,same_count,same_roster in views:
                            if sig[i][h]!=sig[j][h]: continue
                            assert a[i]==a[j]
                            if b[i]!=b[j]:
                                failures.add('local')
                                if same_count: failures.add('count')
                                if same_roster: failures.add('roster')
                    if epoch>=t: continue
                    for i,j,same_count,same_roster in views:
                        if sig[i][h]!=sig[j][h]: continue
                        assert a[i]==a[j]
                        if b[i]!=b[j]:
                            blocked.add('local')
                            if same_count: blocked.add('count')
                            if same_roster: blocked.add('roster')
                for view in ('local','count','roster'):
                    if not lost_at_issue and view not in failed_ties_now:
                        counter[view+'_passes_current']+=1
                        # Two deterministic selectors. Both retain the actual label
                        # if the alternative would be invalid in this epoch.
                        chosen=1-tag
                        counter[f'{view}_try_{chosen}_first_switches']+=1
                        if view in blocked:
                            counter[f'{view}_try_{chosen}_first_past_conflicts']+=1
                        if lost_designated or view in failed_ties_later:
                            counter[f'{view}_try_{chosen}_first_future_conflicts']+=1
                    if not lost_designated and view not in failed_ties_now|failed_ties_later:
                        counter[view+'_passes_current_and_later']+=1
                        if view in blocked: counter[view+'_archive_only_vs_full_forward']+=1
                left_out=[r for r in orig['local']['failures'] if
                         (r['source'],r['case'],r['domain'],r['record'])==(origin,trace['case'],domain_no,v)]
                inside=bool(left_out and left_out[0]['pass_first'] and left_out[0]['pass_last'])
                if blocked and (inside or 'count' in blocked or origin=='dbGaP'):
                    examples.append(dict(source=origin,case=trace['case'],domain=domain_no,record=v,holder=h,
                        issued=t,disclosure=sorted(blocked),middle_only=inside,earlier_issues=left_out[0]['archives'],
                        failed_epochs=sorted({r['epoch'] for r in left_out[0]['rejected']}),
                        current=current_answers,lost_at_issue=lost_at_issue,lost_designated=lost_designated,
                        now_ties=sorted(failed_ties_now),later_ties=sorted(failed_ties_later)))
                for view in blocked:
                    all_ids[view].add((origin,trace['case'],domain_no,v))
                    counter[view+'_alternate_conflict']+=1
                    counter[view+'_zero_conflict']+=int(tag==1)
                    if not lost_at_issue and view not in failed_ties_now:
                        counter[view+'_archive_only_vs_current']+=1
                        if not lost_designated:
                            counter[view+'_archive_conflict_but_all_designations_preserved']+=1
                    seen.add(view)
                counter["no_designation_at_issue"]+=int(not current_slots)
                counter["alternate_loses_current"]+=int(lost_at_issue)
                counter["zero_loses_current"]+=int(lost_at_issue and tag==1)
                counter["zero_loses_designated_outcome"]+=int(lost_zero)
        for view in seen:
            tracelevel[view]+=1
            counter[view+'_histories']+=1
    for view in ('local','count','roster'):
        reference={(x['source'],x['case'],x['domain'],x['record']) for x in orig[view]['failures']}
        assert all_ids[view]==reference
    combined=sum(totals.values(), Counter())
    assert combined["successor_issues"]==832 and combined["local_alternate_conflict"]==135
    assert combined["local_zero_conflict"]==0
    return dict(source=totals,all=combined,affected_histories=tracelevel,case_diagnostics=examples)
if __name__=='__main__':
    r=analyze()
    print(json.dumps(r))
    (HERE/'archive_scope.json').write_text(json.dumps(r,indent=2)+'\n')
