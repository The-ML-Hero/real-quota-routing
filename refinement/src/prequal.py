"""PReQuaL algorithm reproduction: async pool, HCL, age/reuse/worst eviction.

Implements the published mechanisms; this is not Google's production RPC system.
Transport and parameter adaptations are documented separately.
"""
import collections
import math
import random
import threading


class Prequal:
    def __init__(self,n,seed=1,pool_size=2,rprobe=3,rremove=1,quantile=.84,timeout=1,delta=1):
        if n<2 or not 1<=pool_size<n:raise ValueError('require 1 <= pool size < replica count')
        self.n=n;self.m=pool_size;self.rprobe=rprobe;self.rremove=rremove;self.q=quantile;self.timeout=timeout
        denominator=(1-pool_size/n)*rprobe-rremove
        if denominator<=0:raise ValueError('probe rates cannot maintain the configured pool')
        self.reuse=max(1,(1+delta)/denominator)
        self.rng=random.Random(seed);self.pool=[];self.rifs=collections.deque(maxlen=1024)
        self.lock=threading.Lock();self.probe_acc=0;self.remove_acc=0;self.removals=0
        self.fallbacks=0;self.probes_sent=0;self.probes_failed=0

    def receive(self,index,rif,latency,received):
        with self.lock:
            budget=math.floor(self.reuse)+(self.rng.random()<self.reuse%1)
            self.pool.append(dict(index=index,rif=rif,latency=latency,received=received,budget=budget))
            self.rifs.append(rif)
            if len(self.pool)>self.m:self.pool.remove(min(self.pool,key=lambda x:x['received']))

    def threshold(self):
        values=sorted(self.rifs)
        return values[min(len(values)-1,int(self.q*(len(values)-1)))] if values else 0

    def choose(self,now):
        with self.lock:
            self.pool=[p for p in self.pool if now-p['received']<=self.timeout]
            threshold=self.threshold()
            if len(self.pool)<2:
                selected=self.rng.randrange(self.n);self.fallbacks+=1
            else:
                cold=[p for p in self.pool if p['rif']<=threshold]
                candidates=cold or self.pool
                score=(lambda p:(p['latency'],p['rif'])) if cold else (lambda p:(p['rif'],p['latency']))
                best=min(score(p) for p in candidates)
                picked=self.rng.choice([p for p in candidates if score(p)==best]);selected=picked['index']
                picked['rif']+=1;picked['budget']-=1
                if picked['budget']<=0:self.pool.remove(picked)
            self.remove_acc+=self.rremove
            while self.remove_acc>=1 and self.pool:
                self.remove_acc-=1
                if self.removals%2==0:worst=min(self.pool,key=lambda p:p['received'])
                else:
                    hot=[p for p in self.pool if p['rif']>threshold]
                    worst=max(hot,key=lambda p:(p['rif'],p['latency'])) if hot else max(self.pool,key=lambda p:(p['latency'],p['rif']))
                self.pool.remove(worst);self.removals+=1
            if not self.pool:self.remove_acc%=1
            self.probe_acc+=self.rprobe
            count=int(self.probe_acc);self.probe_acc-=count
            targets=[]
            while count:
                batch=self.rng.sample(range(self.n),min(self.n,count));targets.extend(batch);count-=len(batch)
            self.probes_sent+=len(targets)
            return selected,targets
