"""Exact fixed-branch selection. No solver or graph metadata required."""
from functools import lru_cache
from itertools import combinations

def hit(x,y):
    return x & y == x

def ties(menu,y):
    return tuple((i,j) for i,j in combinations(range(len(menu)),2)
                 if hit(menu[i],y)==hit(menu[j],y))

def valid(x,t,y):
    return all(hit(x[i],y)==hit(x[j],y) for i,j in t)

def rules(menu,t):
    return tuple((menu[i],menu[j]) for u,v in t for i,j in ((u,v),(v,u)))

def closure(y,H):
    while True:
        before=y
        for a,b in H:
            if hit(a,y):
                y |= b
        if y==before:
            return y

class Search:
    def __init__(self,C):
        self.C=C
        self.theories=set((t,H+rules(C.common(),t)) for H,t in zip(C.prefix,C.t))
        self.fixed=C.fixed
        self.jobs=[(C.t[i],y) if closure(y,C.prefix[i])==y else None for i,y in C.jobs]
        self.nodes=self.calls=0
        self.cl=lru_cache(None)(closure)
        self.U=self.extend(C.caps(),())
        assert self.U
    def extend(self,start,ids):
        self.calls+=1
        if any(self.jobs[j] is None for j in ids):
            return None
        checks=self.fixed+[self.jobs[j] for j in ids]
        x=list(start)
        while True:
            last=tuple(x)
            for t,y in checks:
                for i,j in t:
                    if hit(x[i],y):
                        x[j]&=y
                    if hit(x[j],y):
                        x[i]&=y
            for t,H in self.theories:
                for i,j in t:
                    x[j]&=self.cl(x[i],H)
                    x[i]&=self.cl(x[j],H)
            if any(not hit(b,p) for b,p in zip(self.C.base,x)):
                return None
            if last==tuple(x):
                return last
    def greedy(self,order):
        x=self.U
        kept=()
        for i in order:
            test=self.extend(x,kept+(i,))
            if test:
                kept+=(i,)
                x=test
        return x
    def joint(self):
        self.best=max([self.U,self.greedy(self.C.ids),self.greedy(self.C.ids[::-1])],key=self.C.score)
        self.lb=self.C.score(self.best)
        self.visit((),self.C.ids,self.U)
        return self.best
    def visit(self,forced,free,x):
        self.nodes+=1
        bound=len(forced)+len(free)
        remaining=free
        branch=None
        while bound>self.lb:
            # Extract a conflicting prefix, skipping constraints already implied
            # by the current *fixed* masks only if later rechecked.
            core=()
            y=x
            for j in remaining:
                core+=(j,)
                y=self.extend(y,forced+core)
                if y is None:
                    break
            if y is not None:
                score=self.C.score(y)
                if score>self.lb:
                    self.lb,self.best=score,y
                break
            for j in core:
                smaller=tuple(k for k in core if k!=j)
                if self.extend(x,forced+smaller) is None:
                    core=smaller
            if branch is None:
                branch=core
            bound-=1
            remaining=tuple(j for j in remaining if j not in core)
        if bound<=self.lb or not branch:
            return
        # Partition by the first dropped member of a conflict.
        for j in branch:
            free=tuple(k for k in free if k!=j)
            self.visit(forced,free,x)
            if bound<=self.lb or j==branch[-1]:
                break
            forced+=(j,)
            x=self.extend(x,forced)
            assert x


class Instance:
    def __init__(self,base,caps,reference,fixed,observers,jobs):
        self.base=tuple(base)
        self.upper=tuple(caps)
        self.ref=tuple(reference)
        self.fixed=[(tuple(map(tuple,t)),y) for t,y in fixed]
        index={h:i for i,h in enumerate(observers)}
        self.t=[tuple(map(tuple,t)) for t,H in observers.values()]
        self.prefix=[tuple(map(tuple,H)) for t,H in observers.values()]
        self.jobs=[(index[h],y) for h,y in jobs]
        self.ids=tuple(range(len(self.jobs)))
        self.width=self.rounds=self.fallback=0
        self.backend=None
        if not (len(self.ref)==len(self.base)==len(self.upper)
                and all(hit(a,b) and hit(b,c) for a,b,c in zip(self.base,self.ref,self.upper))
                and all(valid(self.ref,t,y) for t,y in self.fixed)):
            raise ValueError('infeasible reference')

    def common(self):
        return self.ref

    def caps(self):
        return self.upper

    def score(self,x):
        return sum(closure(y,self.prefix[i])==y and valid(x,self.t[i],y)
                   for i,y in self.jobs)

def select(base,caps,reference,fixed,observers,jobs,method='Joint'):
    return solve(Instance(base,caps,reference,fixed,observers,jobs),method)

def solve(c,method):
    if method=='Reference':
        return c.ref
    if method in ('Joint','Joint legacy'):
        c.width=c.rounds=c.fallback=0
        c.backend='elimination'
        try:
            return eliminate(c)
        except TooWide:
            c.fallback=1
        if method=='Joint':
            try:
                from pysat.examples.rc2 import RC2
            except ImportError:
                pass
            else:
                return solve(c,'RC2')
        method='Search'
    if method=='RC2':
        from maxsat_solver import maxsat

        x,c.rounds=maxsat(c)
        c.backend='rc2'
        return x
    s=Search(c)
    if method=='Search':
        c.backend='search'
        return s.joint()
    if method=='Greatest Masks':
        return s.U
    if method=='Greedy':
        return s.greedy(c.ids)
    if method=='Greedy reverse':
        return s.greedy(c.ids[::-1])
    if method=='Best of three':
        return max((s.U,s.greedy(c.ids),s.greedy(c.ids[::-1])),key=c.score)
    raise ValueError(method)

class TooWide(Exception):
    pass

LIMIT=10

def subsets(s):
    k=s
    while True:
        yield k
        if not k:
            return
        k=(k-1)&s

def bits(s):
    while s:
        b=s&-s
        yield b
        s-=b

def eliminate(c):
    # Candidate-local fact bits occupy disjoint slices in one Python integer.
    stride=max((u.bit_length() for u in c.upper),default=0)
    free=[u^b for b,u in zip(c.base,c.upper)]
    hard=-(len(c.jobs)+1)
    factors=[]
    def add(t,y,weight):
        # A pass expression is False (sentinel -1), True (0), or a
        # zero-test on selected bits. Remove equal expressions before sizing.
        tests=[((u & ~y) << (i*stride)) if hit(b,y) else -1
               for i,(b,u) in enumerate(zip(c.base,free))]
        pairs=[(tests[i],tests[j]) for i,j in t if tests[i]!=tests[j]]
        if not pairs:
            return
        scope=0
        for a,b in pairs:
            scope|=max(a,0)|max(b,0)
        if not scope:
            assert weight!=hard
            return
        c.width=max(c.width,scope.bit_count())
        if scope.bit_count()>LIMIT:
            raise TooWide
        table={}
        for v in subsets(scope):
            ok=all((a!=-1 and not (a&v))==(b!=-1 and not (b&v)) for a,b in pairs)
            table[v]=0 if ok else weight
        factors.append((scope,table))
    for t,y in c.fixed:
        add(t,y,hard)
    for i,y in c.jobs:
        if closure(y,c.prefix[i])==y:
            add(c.t[i],y,-1)
    theories=sorted(set((t,H+rules(c.ref,t)) for t,H in zip(c.t,c.prefix)))
    while True:
        c.rounds+=1
        selected=max_sum(factors,c)
        x=tuple(b|(u&(selected>>(stride*i))) for i,(b,u) in enumerate(zip(c.base,free)))
        cuts=set()
        for t,H in theories:
            cache={}
            for a,b in rules(x,t):
                if hit(b,a):
                    continue
                if a not in cache:
                    cache[a]=closure(a,H)
                if not hit(b,cache[a]):
                    cuts.add((t,cache[a]))
        if not cuts:
            return x
        for t,y in sorted(cuts):
            add(t,y,hard)

def max_sum(factors,c):
    active=factors.copy()
    stack=[]
    while active:
        neighbors={}
        for scope,_ in active:
            for b in bits(scope):
                neighbors[b]=neighbors.get(b,0)|scope
        b=min(neighbors,key=lambda bit:(neighbors[bit].bit_count(),bit))
        scope=neighbors[b]
        c.width=max(c.width,scope.bit_count())
        if c.width>LIMIT:
            raise TooWide
        rest=scope^b
        bucket=[pair for pair in active if pair[0]&b]
        active=[pair for pair in active if not pair[0]&b]
        table={}
        choices={}
        for v in subsets(rest):
            lo=hi=0
            for mask,f in bucket:
                key=v&mask
                lo+=f[key]
                hi+=f[key|b]
            choices[v]=b if hi>lo else 0
            table[v]=max(lo,hi)
        stack.append((rest,choices))
        if rest:
            active.append((rest,table))
    selected=0
    for mask,choices in reversed(stack):
        selected|=choices[selected&mask]
    return selected
