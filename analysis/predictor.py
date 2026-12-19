"""Causal offline prognostic test with routing held at shortest queue.

Defined before the monitoring block runs. Uses delivered event timestamps and
past coordinator feedback only; does not change routing or claim counterfactual
outcomes. Initial event-prefix state may be absent, so coverage is reported.
"""
import collections
import heapq
import json
import pathlib
import statistics
import sys

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from budget import finish_time,group_estimates


def evaluate(study):
    directory=study/'monitoring';metadata=json.loads((directory/'metadata.json').read_text())
    configuration={int(k):v for k,v in metadata['configuration'].items()};paths=metadata['lane_paths'];results=[]
    for summary in json.loads((directory/'summaries.json').read_text()):
        if summary['policy']!='least_queue_monitor_on':continue
        name=f"seed{summary['seed']}-{summary['policy']}"
        requests=[json.loads(line) for line in (directory/f'{name}-requests.jsonl').open()]
        events=[json.loads(line) for line in (directory/f'{name}-events.jsonl').open() if '"cgid"' in line]
        states={};active=[{} for _ in range(4)];completed=[];history=[collections.deque(maxlen=512) for _ in range(4)]
        errors=collections.defaultdict(list);index=0;reasons=collections.Counter();pending_mismatches=0
        for r in requests:
            now=r['dispatched'];stamp=round(now*1e9)
            while completed and completed[0][0]<=now:
                _,_,old=heapq.heappop(completed);lane=old['replica'];active[lane].pop(old['id'])
                if old['ok']:history[lane].append(old)
            if [len(a) for a in active]!=r['pending']:pending_mismatches+=1
            while index<len(events) and events[index]['delivered_ns']<=stamp:
                e=events[index];index+=1
                if e['ns']>stamp or e['received_ns']>stamp:raise RuntimeError('Future kernel event in prognostic test')
                state=states.setdefault(e['cgid'],dict(blocked={}))
                if e['kind'] in [1,2]:state['blocked'][e['cpu']]=bool(e['blocked'])
                if e['kind']==3:state['refill_ns']=e['ns']
                if e['kind']!=4:
                    for k in ['quota_ns','period_ns','next_refill_ns']:state[k]=e[k]
                for k in ['ns','received_ns','delivered_ns','total_cpu_ns','cycle_cpu_ns']:state[k]=e[k]
            groups,diagnostic=group_estimates(stamp,states,configuration)
            if r['ok'] and groups is not None:
                lane=r['replica'];jobs=[[p['cost'] for p in a.values()] for a in active]
                quota=finish_time(now,jobs,paths,groups,lane,r['cost'])-now
                raw_recent=r['recent_latency_prediction']/(r['pending'][lane]+1)
                recent=[old for old in history[lane] if now-old['finished']<=.2]
                if recent:
                    distance=min(abs(old['arrival_rif']-(r['pending'][lane]+1)) for old in recent)
                    conditioned=statistics.median(old['worker_latency_ms']/1000 for old in recent if abs(old['arrival_rif']-(r['pending'][lane]+1))==distance)
                else:conditioned=raw_recent
                actual=r['finished']-now
                for key,prediction in [('quota',quota),('queue',r['queue_prediction']),('recent_raw',raw_recent),
                                       ('recent_times_queue',r['recent_latency_prediction']),('recent_rif_conditioned',conditioned)]:
                    errors[key].append(abs(prediction-actual)*1000)
            else:reasons[diagnostic.get('reason','failed_request')]+=1
            active[r['replica']][r['id']]=r;heapq.heappush(completed,(r['feedback_at'],r['id'],r))
        if pending_mismatches:raise RuntimeError(f'{pending_mismatches} pending-work reconstruction mismatches')
        results.append(dict(seed=summary['seed'],offered=len(requests),evaluated=len(errors['quota']),
                            missing_reasons=dict(reasons),pending_reconstruction_mismatches=pending_mismatches,
                            mae_ms={k:statistics.mean(v) for k,v in errors.items()}))
    return dict(scope='Shortest-queue monitoring-on runs; same executed paths for every predictor; no routing feedback advantage',
                per_seed=results,mean_mae_ms={k:statistics.mean(r['mae_ms'][k] for r in results) for k in results[0]['mae_ms']},
                coverage=sum(r['evaluated'] for r in results)/sum(r['offered'] for r in results))
