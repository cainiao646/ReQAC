"""Enumerate fixed-branch choices and replay fixed-deadline publication decisions."""
from pathlib import Path
import csv, io, json
from collections import Counter, defaultdict
from itertools import combinations, product
from functools import reduce
from math import floor
from operator import and_, or_

out = Path(__file__).resolve().parent
def get(name):
    return (out.parent / name).read_text(encoding="utf-8-sig")
def rows(s):return list(csv.DictReader(io.StringIO(get(s+'.csv'))))
def schedules(a,b):
    return {r['case']:r for s in [a,b] for r in json.loads(get(s+'.json'))}
before=schedules('r64-selection/prepublication','r93-scheduling/holdout_prepublication')
after=schedules('r64-selection/later','r93-scheduling/holdout_later')
clock={(r['case'],int(r['holder'])):(int(r['request_tick']),int(r['list_close_tick']))
 for r in rows('r93-scheduling/arrivals')+rows('r93-scheduling/holdout_arrivals')}
samples=sorted(int(r['elapsed_ns']) for r in rows('r101-activation/activation_raw')
 if r['state']=='existing_target' and r['sample']=='1' and r['bytes']=='10867')
assert len(samples)==240
w=samples[227]/1e6
assert w==1.5579
def k(r):return (r['case'],r['archive'],r['view'])
sets={k(r):r for r in rows('r93-scheduling/conditions')}
arms={(k(r),int(r['deadline']),r['arm']):r for r in rows('r93-scheduling/per_arm')}
# Each bit denotes one observer/profile. Enumerate every compatible tuple and
# evaluate the upper and lower sets in the paper directly, without Horn iteration.
def replay(key):
 case,history,view=key
 obj=before[case]; d=obj['width']; n=1<<d; roster=obj['roster']; b=tuple(obj['menu'])
 m=len(roster); H=(1<<(n*m))-1; stride=H//((1<<n)-1)
 accepts=[sum(1<<y for y in range(n) if (y&a)==a) for a in range(n)]
 expanded=[v*stride for v in accepts]
 observed=sum(1<<r for r in set(roster))
 def pairs(menu):
  for i,j in combinations(range(len(menu)),2):
   def eq(h):return not (accepts[menu[i]]^accepts[menu[j]])>>roster[h]&1
   t=sum(((1<<n)-1)<<(h*n) for h in range(m) if eq(h) and (view=='own' or eq((h+1)%m)))
   if t:yield i,j,t
 def keep(C,masks,ties):
  for i,j,t in ties:C&=~((expanded[masks[i]]^expanded[masks[j]])&t)
  return C
 old=obj['old'] if history=='prior' else []
 prior=keep(H,old,pairs(old)); ties=list(pairs(b))
 g=reduce(and_,(r for r in roster if any(r&a==a for a in b)),n-1)
 base=keep(prior,b,ties)
 ref=keep(prior,tuple(a|g for a in b),ties)
 assert base & ~ref==0
 limits=[[u for u in range(n) if u&a==a and not (accepts[u]^accepts[a])&observed] for a in b]
 family={};baseunion=0
 for x in product(*limits):
  space=keep(prior,x,ties)
  if base&~space==0:baseunion |=space
  if ref&~space==0:family[x]=space
 U=tuple(reduce(or_,s) for s in zip(*family))
 allpairs=reduce(or_,family.values())
 assert allpairs==baseunion
 E=prior
 for i,j,t in ties:E&=~(t&((expanded[U[i]]&~expanded[b[j]])|(expanded[U[j]]&~expanded[b[i]])))
 cert=E==family[U]
 assert not family[U]&~E and not allpairs&~E
 c=sets[key]
 assert tuple(map(int,c['U_masks'].split()))==U and bool(c['certificate_depth'])==cert
 Q=after[case]['requests']
 events=[(clock[case,h][0],1<<(n*h+y)) for h,y in Q]
 close=next(iter({clock[case,h][1] for h,y in Q}))
 assert all(clock[case,h][1]==close for h,y in Q) and close==int(c['close_tick'])
 first=min(t for t,y in events)
 schedule=sum(y for t,y in events)
 best=lambda obs:min(family,key=lambda x:(-(family[x]&obs).bit_count(),x!=U,x))
 X=best(schedule)
 assert tuple(map(int,c['exact_masks'].split()))==X
 assert (family[X]&schedule).bit_count()==int(c['list_optimum'])
 scope=c['cohort']
 counts[scope].update(dict(n=1,cert=cert,union_feasible=allpairs in family.values(),U_full=family[U]==allpairs,
   feasible_options=allpairs.bit_count(),missed_options=(allpairs&~family[U]).bit_count(),
   varying_family=len(set(family.values()))>1,cert_and_vary=cert and len(set(family.values()))>1,
   below_opt=U!=X,certified_lists=cert,projectable=first>w and cert))
 for D in [8,16]:
  decide=min(D,close)
  for arm in ['immediate_U','full_defer','wait_until_deadline','two_step_defer']:
   r=arms[key,D,arm]; t=int(r['publish_tick'])
   assert t==(0 if arm=='immediate_U' or arm=='full_defer' and cert or arm=='two_step_defer' and cert and int(c['certificate_depth'])<=2 else decide)
   x=X if t==close else U
   assert r['masks']==' '.join(map(str,x))
   score=(family[x]&schedule).bit_count()
   assert score==int(r['admitted'])
   stats[scope,D,arm].update(dict(n=1,before_first=t+w<first,ready=t+w<=close,admissions=score,
     admissions_where_ready=score*(t+w<=close),ticks=t,late_unconfirmed=not cert and t+w>close,
     premature_fallback=not cert and t<close and arm!='immediate_U',optimal=score==int(c['list_optimum'])))
  # A counterfactual. Known closing time, 1 ms ticks, no solver latency.
  # Both prefix arms only see arrivals through the cutoff. They have no
  # guarantee on unseen requests. Strict excludes same-tick arrivals.
  stop=min(D,floor(close-w))
  for tight in [False,True]:
   obs=sum(y for t,y in events if t<stop or (not tight and t==stop))
   pref=best(obs)
   if pref!=U:
    changes.append(dict(key=key,D=D,strict=tight,prefix=obs.bit_count(),close=close,cut=stop,U=U,pref=pref,
      immediate=(family[U]&schedule).bit_count(),after=(family[pref]&schedule).bit_count()))
   for label,t in [('prefix',stop),('two_prefix',0 if cert and int(c['certificate_depth'])<=2 else stop),('full_prefix',0 if cert else stop)]:
    x=U if t==0 else pref
    assert x==pref
    score=(family[x]&schedule).bit_count()
    stats[scope,D,label+('_strict' if tight else '')].update(dict(n=1,before_first=t+w<first,
      ready=t+w<=close,admissions=score,admissions_where_ready=score*(t+w<=close),ticks=t,optimal=score==int(c['list_optimum'])))
counts=defaultdict(Counter);stats=defaultdict(Counter);changes=[]
for key in sets:replay(key)
summary=[dict(cohort=c,D=D,rule=arm,**r,mean_ticks=round(r['ticks']/r['n'],6))
 for (c,D,arm),r in sorted(stats.items())]
res=dict(activation_ms=w,coverage=counts,
 posthoc_assumptions='Known closure, tick 1 ms, zero computation, p95 replacement of synthetic JSON. Strict excludes same-tick events. No delivery-time inference.',
 outcomes=summary,non_U=changes)
(out/'independent_results.json').write_text(json.dumps(res,indent=2)+'\n',encoding='utf-8')
print(counts)
for r in summary:
 if r['cohort']=='fresh' and r['D']==16:print(r)
print('Changes:',changes[:3])
