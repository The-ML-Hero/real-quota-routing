"""Joint CPU-budget service simulation and causal event ingestion.

CPU quotas are upper bounds, not reservations. Predictions are estimates.
"""
import collections
import copy
import json
import pathlib
import threading
import time


class EventFeed:
    def __init__(self,path):
        self.path=pathlib.Path(path);self.lock=threading.Lock();self.states={};self.rows=[]
        self.stop=threading.Event();self.ready=False;self.heartbeat=None;self.error=None;self.cpu_ns=0
        self.thread=threading.Thread(target=self.run,daemon=True)
    def run(self):
        start=time.thread_time_ns()
        try:
            while not self.path.exists() and not self.stop.wait(.1):pass
            if self.stop.is_set():return
            with self.path.open('rb') as f:
                # Each experiment starts a fresh causal reader. Do not replay an
                # ever-growing previous experiment as if it were live telemetry.
                header=f.readline()
                if header.endswith(b'\n') and header:
                    initial=json.loads(header)
                    if initial.get('ready') and initial.get('protocol_version')==2:
                        with self.lock:
                            self.ready=True;self.rows.append(initial)
                        f.seek(0,2)
                    else:f.seek(0)
                else:f.seek(0)
                while not self.stop.is_set():
                    position=f.tell();line=f.readline()
                    if not line or not line.endswith(b'\n'):
                        f.seek(position);self.stop.wait(.002);continue
                    event=json.loads(line);event['delivered_ns']=time.monotonic_ns();self.cpu_ns=time.thread_time_ns()-start
                    with self.lock:
                        self.rows.append(event)
                        if event.get('ready'):
                            if event.get('protocol_version')!=2:raise ValueError('Observer protocol 2 is required')
                            self.ready=True
                        if event.get('heartbeat'):self.heartbeat=event;continue
                        if 'cgid' not in event:continue
                        state=self.states.setdefault(event['cgid'],dict(blocked={}))
                        if event['kind'] in [1,2]:state['blocked'][event['cpu']]=bool(event['blocked'])
                        if event['kind']==3:state['refill_ns']=event['ns']
                        if event['kind']!=4:
                            for key in ['quota_ns','period_ns','next_refill_ns']:state[key]=event[key]
                        for key in ['ns','received_ns','delivered_ns','total_cpu_ns','cycle_cpu_ns']:state[key]=event[key]
        except BaseException as e:self.error=repr(e)
        finally:self.cpu_ns=time.thread_time_ns()-start
    def snapshot(self,ids=None):
        with self.lock:return copy.deepcopy(self.states if ids is None else {g:self.states[g] for g in ids if g in self.states})
    def alive(self):
        with self.lock:
            if not self.ready or self.heartbeat is None:return False
            now=time.monotonic_ns()
            return all(0<=now-self.heartbeat[key]<2_000_000_000 for key in ['delivered_ns','received_ns'])


def finish_time(now,jobs,paths,groups,candidate_lane,candidate_cost,ignore_shared=False):
    """Event-driven simulation of all lanes, shared budgets and periodic refills.

Each lane has one CPU of execution rate. Shared ancestors are decremented once
per active descendant lane, not given an independent budget copy per replica.
Time and work are seconds. Candidate is appended after existing lane work.
"""
    queues=[collections.deque(float(x) for x in lane) for lane in jobs]
    queues[candidate_lane].append(float(candidate_cost))
    target_index=len(queues[candidate_lane])-1
    if ignore_shared:
        counts=collections.Counter(g for path in paths for g in path)
        copies={}
        new_paths=[]
        for lane,path in enumerate(paths):
            new=[]
            for g in path:
                key=(g,lane) if counts[g]>1 else g
                copies[key]=groups[g];new.append(key)
            new_paths.append(new)
        groups=copies;paths=new_paths
    budgets={g:dict(quota=s['quota'],period=s['period'],remaining=max(0,s['remaining']),next=s['next']) for g,s in groups.items()}
    t=now;completed=0;steps=0
    while queues[candidate_lane]:
        steps+=1
        if steps>10000:raise RuntimeError('service simulation did not converge')
        for state in budgets.values():
            if state['next']<=t+1e-10:
                skipped=max(1,int((t-state['next'])/state['period'])+1)
                state['next']+=skipped*state['period'];state['remaining']=state['quota']
        active=[i for i,q in enumerate(queues) if q and all(budgets[g]['remaining']>1e-10 for g in paths[i])]
        next_refill=min((s['next'] for s in budgets.values()),default=t+1)
        if not active:
            t=next_refill;continue
        rates=collections.Counter(g for i in active for g in paths[i])
        dt=min([queues[i][0] for i in active]+[budgets[g]['remaining']/rate for g,rate in rates.items()]+[next_refill-t])
        if dt<=1e-12:raise RuntimeError('nonpositive service step')
        t+=dt
        for g,rate in rates.items():budgets[g]['remaining']=max(0,budgets[g]['remaining']-dt*rate)
        for i in active:
            queues[i][0]-=dt
            if queues[i][0]<=1e-10:
                queues[i].popleft()
                if i==candidate_lane:
                    if completed==target_index:return t
                    completed+=1
    return t


def group_estimates(now_ns,states,configuration,max_age_ns=20_000_000):
    """Build estimates from actual events. No scripted quota phase is supplied."""
    groups={};ages=[]
    for cgid,cfg in configuration.items():
        state=states.get(cgid)
        if not state or 'next_refill_ns' not in state:return None,dict(reason='no_refill_observation',cgid=cgid)
        age=now_ns-state['delivered_ns'];ages.append(age)
        next_refill=state['next_refill_ns'];period=cfg['period_ns']
        if age>max_age_ns and next_refill<=now_ns:
            return None,dict(reason='stale_phase',cgid=cgid,age_ns=age)
        # Per-CPU residual slices and race ordering make this an estimate.
        used=state['cycle_cpu_ns']
        remaining=max(0,cfg['quota_ns']-used)
        if next_refill<=now_ns:
            cycles=(now_ns-next_refill)//period+1
            next_refill+=cycles*period;remaining=cfg['quota_ns']
        groups[cgid]=dict(quota=cfg['quota_ns']/1e9,period=period/1e9,remaining=remaining/1e9,next=next_refill/1e9)
    return groups,dict(max_event_age_ns=max(ages,default=0))
