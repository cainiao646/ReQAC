import csv, random, sys, time, tracemalloc, statistics, platform, gc
from collections import defaultdict, deque, Counter
from itertools import permutations
from pathlib import Path
try:
    import z3
except ImportError:
    z3=None

def sat(a,y):
    return a&y==a

def instance(d,n,t,seed):
    r=random.Random(seed)
    full=(1<<d)-1
    holders=[r.randrange(1,full) for _ in range(3)]
    def menu():
        s=[]
        while len(s)<n:
            x=sum(1<<i for i in r.sample(range(d),r.choice([1,1,2,2,3])))
            if x not in s: s.append(x)
        return s
    bases=menu()
    old=[menu() for _ in range(t)]
    cap=[full]*n
    g=full
    for a in holders:
        for i,x in enumerate(bases):
            if sat(x,a):
                cap[i]&=a
                g&=a
    ref=[x|g for x in bases]
    cs=[]
    for a in holders:
        def pairs(m):
            return [(i,j) for i,j in permutations(range(n),2) if sat(m[i],a)==sat(m[j],a)]
        edges=pairs(bases)
        rules=[(m[i],m[j]) for m in old for i,j in pairs(m)]+[(ref[i],ref[j]) for i,j in edges]
        assert all(not sat(x,a) or sat(y,a) for x,y in rules)
        cs.append((edges,rules))
    return d,cap,ref,cs

def close(x,rules):
    while True:
        prev=x
        for a,b in rules:
            if sat(a,x): x|=b
        if x==prev:return x

def scan(c,limit=False):
    d,u,r,cs=c
    x=u.copy()
    rounds=0
    while True:
        prev=x.copy()
        for edges,rules in cs:
            for i,j in edges:
                x[j]&=close(prev[i] if limit else x[i],rules)
        if prev==x:return x,rounds
        if limit and rounds==2:return r,-1
        rounds+=1

def work(c):
    d,u,r,cs=c
    x=u.copy()
    links=[defaultdict(list) for _ in x]
    for h,(edges,rules) in enumerate(cs):
        for i,j in edges:links[i][h].append(j)
    q=deque(range(len(x)))
    pending=set(q)
    while q:
        i=q.popleft()
        pending.remove(i)
        for h,js in links[i].items():
            y=close(x[i],cs[h][1])
            for j in js:
                if not sat(x[j],y):
                    x[j]&=y
                    if j not in pending:
                        pending.add(j)
                        q.append(j)
    return x,0

def bits(v):
    while v:
        a=v&-v
        yield a
        v-=a

def profiles(c):
    d,u,r,cs=c
    for edges,rules in cs:
        for y in range(1<<d):
            if all(not sat(a,y) or sat(b,y) for a,b in rules):
                yield edges,y

def horn(c):
    d,u,r,cs=c
    clauses=set()
    for edges,y in profiles(c):
        for i,j in edges:
            if not (u[j]&~y):continue
            body=tuple((i,a) for a in bits(u[i]&~y))
            for b in bits(u[j]&~y):clauses.add((body,(j,b)))
    links=defaultdict(list)
    head=[]
    count=[]
    q=deque()
    for k,(body,v) in enumerate(clauses):
        head.append(v)
        count.append(len(body))
        if not body:q.append(v)
        for lit in body:links[lit].append(k)
    x=u.copy()
    while q:
        i,a=q.popleft()
        if x[i]&a:
            x[i]^=a
            for k in links[i,a]:
                count[k]-=1
                if not count[k]:q.append(head[k])
    return x,len(head)

def opt(c):
    d,u,r,cs=c
    o=z3.Optimize()
    vs=[{b:z3.Bool(f'x{i}_{b}') for b in bits(v)} for i,v in enumerate(u)]
    for edges,y in profiles(c):
        pos=[z3.Not(z3.Or([v for b,v in row.items() if not b&y])) for row in vs]
        o.add(*[pos[i]==pos[j] for i,j in edges if i<j])
    o.maximize(z3.Sum([z3.If(v,1,0) for row in vs for v in row.values()]))
    assert o.check()==z3.sat
    m=o.model()
    return [sum(b for b,v in row.items() if z3.is_true(m.eval(v))) for row in vs],0

def stress():
    with open('stress.csv','w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['n','seed','rounds','different','gain'])
        for n in (3,4,6,8):
            stats=Counter()
            for seed in range(100000,105000):
                c=instance(7,n,1,seed)
                x,k=scan(c,True)
                exact=scan(c)[0]
                assert exact==work(c)[0]
                gain=0
                if k<0:
                    assert exact==horn(c)[0]
                    d,u,r,cs=c
                    for edges,rules in cs:
                        for y in range(1<<d):
                            if all(not sat(a,y) or sat(b,y) for a,b in rules[:-len(edges)]):
                                def ok(m):return all(sat(m[i],y)==sat(m[j],y) for i,j in edges)
                                gain+=ok(exact)-ok(r)
                w.writerow([n,seed,k,int(x!=exact),gain])
                stats[k]+=1
                stats['diff']+=x!=exact
                stats['gain']+=gain>0
            print(n,stats,flush=True)

def run():
    print(platform.platform(),sys.version,z3 and z3.get_version_string(),flush=True)
    with open('raw.csv','w',newline='') as f:
        w=csv.writer(f)
        w.writerow(['d','n','history','seed','method','median_us','peak_bytes','fallback','different','clauses'])
        for d,n,t in [(7,4,1),(10,4,1),(7,8,1),(7,16,1),(7,4,4),(7,4,16),(32,4,1),(64,4,1),(12,4,1)]:
            stats=defaultdict(list)
            for seed in range(10):
                c=instance(d,n,t,seed)
                exact=scan(c)[0]
                assert all(sat(a,b) for a,b in zip(c[2],exact))
                methods=dict(scan=scan,two=lambda c:scan(c,True),work=work)
                if d<=12:methods['horn']=horn
                if z3 and d==7 and n<=8:methods['z3']=opt
                items=list(methods.items())
                random.Random(100+seed).shuffle(items)
                for name,fn in items:
                    x,k=fn(c)
                    assert x==exact or (name=='two' and k<0)
                    times=[]
                    for _ in range(3):
                        start=time.perf_counter_ns()
                        fn(c)
                        times.append((time.perf_counter_ns()-start)/1e3)
                    peak=''
                    if name!='z3' and d<=10:
                        gc.collect()
                        tracemalloc.start()
                        fn(c)
                        peak=tracemalloc.get_traced_memory()[1]
                        tracemalloc.stop()
                    us=statistics.median(times)
                    stats[name].append(us)
                    w.writerow([d,n,t,seed,name,us,peak,int(k<0),int(x!=exact),k if name=='horn' else ''])
                f.flush()
            print(d,n,t,{a:round(statistics.median(v),2) for a,v in stats.items()},flush=True)
if __name__=='__main__':
    if not __debug__:raise ValueError('enable assertions')
    stress() if 'stress' in sys.argv else run()
