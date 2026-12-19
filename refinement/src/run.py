#!/usr/bin/env python3
"""Real cgroup-quota routing experiments on genuine MNIST inference."""
import argparse
import collections
import concurrent.futures
import hashlib
import http.client
import json
import os
import pathlib
import random
import socket
import statistics
import subprocess
import sys
import threading
import time
import numpy as np
from budget import EventFeed,finish_time,group_estimates
from prequal import Prequal
from guard import compact_jobs,guarded_choice,observed_choice

ROOT=pathlib.Path(__file__).resolve().parents[1]


def cmd(*args):return subprocess.check_output(args,text=True).strip()
def stat(path):return {k:int(v) for k,v in (line.split() for line in (path/'cpu.stat').read_text().splitlines())}
def q(xs,p):return sorted(xs)[min(len(xs)-1,int(p*len(xs)))] if xs else None
def freeport():
    with socket.socket() as s:s.bind(('127.0.0.1',0));return s.getsockname()[1]
def rpc(port,method,path,payload=None,timeout=10):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        c.request(method,path,body=json.dumps(payload,separators=(',',':')) if payload is not None else None,headers={'Content-Type':'application/json'})
        r=c.getresponse();body=r.read()
        if r.status!=200:raise RuntimeError(f'HTTP {r.status}: {body[:100]!r}')
        return json.loads(body)
    finally:c.close()
def group_path(unit):return pathlib.Path('/sys/fs/cgroup')/cmd('systemctl','--user','show',unit,'--property=ControlGroup','--value').lstrip('/')
def limit(unit,quota,period_ms):
    if quota=='infinity':quota=''
    cmd('systemctl','--user','set-property','--runtime',unit,f'CPUQuota={quota}',f'CPUQuotaPeriodSec={period_ms}ms')


def run(args):
    out=pathlib.Path(args.output);out.mkdir(parents=True,exist_ok=False)
    source_files=[p for p in pathlib.Path(__file__).parent.iterdir() if p.suffix in ['.py','.c','.sh']]
    for p in source_files:(out/p.name).write_bytes(p.read_bytes())
    data=np.load(args.data);pixels=data['pixels'].tolist();expected=data['predictions'].tolist();labels=data['labels'].tolist()
    project=pathlib.Path(args.project);units=[];slices=[];pools=[];feed=None;thermal_stop=threading.Event();thermal=[]
    metadata=dict(status='starting',arguments=vars(args),created_utc=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
        scope='actual cgroup v2 CPU quotas; real MNIST; four replicas on one physical host; no artificial pauses',
        source_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
        model_sha256=hashlib.sha256((project/'.build/inference.wasm').read_bytes()).hexdigest(),
        observer_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [ROOT/'build/observer',ROOT/'build/observer.bpf.o']},
        dataset_sha256=hashlib.sha256(pathlib.Path(args.data).read_bytes()).hexdigest())
    (out/'metadata.json').write_text(json.dumps(metadata,indent=2))
    summary=[]
    def monitor():
        while not thermal_stop.is_set():
            row=dict(at=time.monotonic(),thermal={},frequency_khz={})
            for p in pathlib.Path('/sys/class/thermal').glob('thermal_zone*/temp'):
                try:row['thermal'][str(p)]=int(p.read_text())
                except OSError:pass
            for i in [4,6,8,10]:
                try:row['frequency_khz'][i]=int(pathlib.Path(f'/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq').read_text())
                except OSError:pass
            thermal.append(row);thermal_stop.wait(1)
    thermal_thread=threading.Thread(target=monitor,daemon=True);thermal_thread.start()
    try:
        if args.source=='events':
            feed=EventFeed(args.events);feed.thread.start()
            until=time.monotonic()+3
            while time.monotonic()<until and not feed.alive():time.sleep(.05)
            if not feed.alive():raise RuntimeError('Kernel observer is not running; start src/start-observer.sh in a terminal. No synthetic signal is substituted.')
        elif any(p in args.policies for p in ['budget','budget_no_shared','ready_gate','budget_compact','budget_guard','budget_guard_no_shared']):
            raise ValueError('Budget policies require the actual event feed')
        os.sched_setaffinity(0,{12,14})
        for g in range(2):
            name=f'edgequota-r{os.getpid()}g{g}.slice';cmd('systemctl','--user','start',name);slices.append(name)
        ports=[];paths=[];cpus=[4,6,8,10]
        for i in range(4):
            unit=f'realquota-{os.getpid()}-{i}.service';p=freeport();ports.append(p)
            cmd('systemd-run','--user','--collect','--unit',unit,'--slice',slices[i//2],
                '--property=RuntimeMaxSec=3600','--property=MemoryMax=1G',f'--property=CPUAffinity={cpus[i]}',
                sys.executable,str(ROOT/'src/worker.py'),'--project',args.project,'--runtime',args.runtime,'--port',str(p))
            units.append(unit);paths.append(group_path(unit))
            until=time.monotonic()+60
            while True:
                try:
                    if rpc(p,'GET','/healthz',timeout=.5)['ready']:break
                except OSError:pass
                if time.monotonic()>until:raise RuntimeError(f'{unit} failed to start')
                time.sleep(.1)
        parent_paths=[group_path(s) for s in slices]
        def payload(seed,index):
            indices=[(seed*137+index*args.batch+j)%len(pixels) for j in range(args.batch)]
            return dict(request_id=f's{seed}-r{index}',images=[pixels[j] for j in indices]),indices
        calibration=[]
        for i,p in enumerate(ports):
            for j in range(8):rpc(p,'POST','/infer',payload(1,j)[0])
            before=stat(paths[i]);begin=time.monotonic();durations=[]
            for j in range(100):
                body,indices=payload(2,j);t=time.monotonic();response=rpc(p,'POST','/infer',body);durations.append(time.monotonic()-t)
                assert [r['class_id'] for r in response['results']]==[expected[k] for k in indices]
            after=stat(paths[i]);calibration.append(dict(worker=i,cpu_seconds=(after['usage_usec']-before['usage_usec'])/1e6/100,
                wall_seconds=statistics.mean(durations),elapsed=time.monotonic()-begin))
        costs=[c['cpu_seconds'] for c in calibration]
        # Real quotas only. Unrestricted calibration precedes enforcement.
        for unit in units:limit(unit,'25%' if args.layout=='independent' else 'infinity',args.period_ms)
        for unit in slices:limit(unit,'50%' if args.layout=='shared' else 'infinity',args.period_ms)
        selected_paths=paths if args.layout=='independent' else parent_paths if args.layout=='shared' else []
        configuration={p.stat().st_ino:dict(quota_ns=int((p/'cpu.max').read_text().split()[0])*1000,
                period_ns=int((p/'cpu.max').read_text().split()[1])*1000,path=str(p)) for p in selected_paths}
        lane_paths=[[paths[i].stat().st_ino] if args.layout=='independent' else [parent_paths[i//2].stat().st_ino] if args.layout=='shared' else [] for i in range(4)]
        expected_quota=args.period_ms*1000*(.25 if args.layout=='independent' else .5)
        assert all(c['quota_ns']==round(expected_quota)*1000 for c in configuration.values())
        metadata.update(calibration=calibration,units=units,slices=slices,paths=[str(p) for p in paths],
                        configuration=configuration,lane_paths=lane_paths,affinity=cpus,wasmtime_version=cmd(str(project/'.tools/wasmtime'),'--version'))
        (out/'metadata.json').write_text(json.dumps(metadata,indent=2))
        clients=concurrent.futures.ThreadPoolExecutor(max_workers=128);probes=concurrent.futures.ThreadPoolExecutor(max_workers=32);pools=[clients,probes]
        for seed in args.seeds:
            policies=args.policies.copy();random.Random(seed).shuffle(policies)
            rate=args.load*(4 if args.layout=='none' else 1)/statistics.mean(costs)
            arrivals=[];offset=0;arng=random.Random(seed)
            while True:
                offset+=arng.expovariate(rate)
                if offset>=args.seconds:break
                arrivals.append(offset)
            for policy in policies:
                needs_events=policy in ['budget','budget_no_shared','ready_gate','budget_compact','budget_guard','budget_guard_no_shared'] or policy.endswith('_monitor_on')
                if policy in ['budget_guard','budget_guard_no_shared'] and args.layout=='none':needs_events=False
                if feed:
                    if not feed.alive():raise RuntimeError('Kernel observer heartbeat expired')
                    pathlib.Path(args.mode).write_text('on\n' if needs_events else 'off\n')
                    until=time.monotonic()+3
                    while time.monotonic()<until:
                        with feed.lock:active=feed.heartbeat.get('monitoring') if feed.heartbeat else None
                        if active==int(needs_events):break
                        time.sleep(.03)
                    else:raise RuntimeError('Observer did not acknowledge monitor mode')
                # Every policy receives equal unmeasured post-quota warmup work.
                warming=[clients.submit(rpc,ports[i],'POST','/infer',payload(seed,-1-j)[0]) for i in range(4) for j in range(8)]
                for f in warming:f.result()
                state_lock=threading.Lock();pending=[{} for _ in range(4)];history=[collections.deque(maxlen=512) for _ in range(4)]
                ewma=[calibration[i]['wall_seconds'] for i in range(4)];rows=[];rng=random.Random(seed+71)
                pq=Prequal(4,seed=seed,pool_size=args.pool_size,rprobe=args.rprobe,rremove=args.rremove)
                probe_futures=[];fallbacks=0;router_cpu_ns=0;snapshots=[]
                before=[stat(p) for p in paths];limiting_before={p.stat().st_ino:stat(p) for p in selected_paths};root_before=feed.heartbeat if feed else None;reader_before=feed.cpu_ns if feed else 0
                feed_start=len(feed.rows) if feed else 0
                main_cpu_start=time.process_time_ns();origin=time.monotonic()+.1
                def do_probe(i):
                    try:
                        r=rpc(ports[i],'GET','/probe',timeout=args.probe_timeout)
                        pq.receive(i,r['rif'],r['latency'],time.monotonic())
                    except Exception:
                        with pq.lock:pq.probes_failed+=1
                if policy=='prequal':
                    initial=[probes.submit(do_probe,i) for i in range(4)]
                    for f in initial:f.result()
                def complete(row,i,body,indices):
                    row['http_start']=time.monotonic()
                    try:
                        response=rpc(ports[i],'POST','/infer',body)
                        values=[v['class_id'] for v in response['results']]
                        valid=values==[expected[k] for k in indices] and all(v['model_id']=='mnist-mlp-v1' for v in response['results'])
                        row.update(ok=valid,classes=values,worker_latency_ms=response['worker_latency_ms'],worker_received=response['received'],worker_started=response['started'],arrival_rif=response['arrival_rif'])
                    except Exception as e:row.update(ok=False,error=repr(e))
                    row['finished']=time.monotonic()
                    with state_lock:
                        row['feedback_at']=time.monotonic();pending[i].pop(row['id'],None)
                        if row['ok']:
                            seconds=row['worker_latency_ms']/1000;ewma[i]=.2*seconds+.8*ewma[i]
                            history[i].append((row['finished'],row['arrival_rif'],seconds))
                futures=[]
                for n,offset in enumerate(arrivals):
                    intended=origin+offset;delay=intended-time.monotonic()
                    if delay>0:time.sleep(delay)
                    body,indices=payload(seed,n);now=time.monotonic();cpu_start=time.thread_time_ns()
                    with state_lock:
                        counts=[len(p) for p in pending]
                        diagnostic={};scores=None;targets=[]
                        if policy=='prequal':i,targets=pq.choose(now)
                        elif policy in ['least_queue','least_queue_monitor_on']:i=min(range(4),key=lambda j:(counts[j],rng.random()))
                        elif policy=='ready_gate':
                            # Same kernel signal as the forecast; current per-CPU
                            # throttling only, no refill or remaining-budget forecast.
                            observed=feed.snapshot(configuration);cutoff=time.monotonic_ns()
                            allowed=[j for j in range(4) if all(not observed.get(g,{}).get('blocked',{}).get(cpus[j],False) for g in lane_paths[j])]
                            diagnostic=dict(observation_cutoff_ns=cutoff,observations={g:observed.get(g) for g in configuration},ready_candidates=allowed)
                            i=min(allowed or list(range(4)),key=lambda j:(counts[j],rng.random()))
                        elif policy=='group_work':
                            # Strong topology-aware control: shares quota knowledge,
                            # but has no kernel phase or remaining-budget signal.
                            work=[sum(r['cost'] for r in lane.values()) for lane in pending]
                            if args.layout=='shared':
                                g=min(range(2),key=lambda g:(sum(work[2*g:2*g+2]),rng.random()))
                                i=min([2*g,2*g+1],key=lambda j:(work[j],rng.random()))
                            else:i=min(range(4),key=lambda j:(work[j],rng.random()))
                        elif policy=='latency':i=min(range(4),key=lambda j:((counts[j]+1)*ewma[j],rng.random()))
                        elif policy=='hcl_direct':i=observed_choice(counts,ewma,history,now,rng)
                        elif policy in ['budget_guard','budget_guard_no_shared'] and args.layout=='none':
                            i=min(range(4),key=lambda j:(counts[j],rng.random()));diagnostic=dict(reason='no_enforced_quota')
                        elif needs_events and policy!='least_work_monitor_on':
                            observed=feed.snapshot(configuration);cutoff=time.monotonic_ns();now=cutoff/1e9
                            groups,diagnostic=group_estimates(cutoff,observed,configuration)
                            diagnostic.update(observation_cutoff_ns=cutoff,observations={g:observed.get(g) for g in configuration})
                            if groups is None:
                                i=min(range(4),key=lambda j:(counts[j],rng.random())) if policy.startswith('budget_guard') else observed_choice(counts,ewma,history,now,rng)
                                fallbacks+=1
                            else:
                                jobs=[[r['cost'] for r in p.values()] for p in pending]
                                if policy in ['budget_compact','budget_guard','budget_guard_no_shared']:jobs=compact_jobs(jobs)
                                scores=[finish_time(now,jobs,lane_paths,groups,j,costs[j],ignore_shared=policy in ['budget_no_shared','budget_guard_no_shared'])-now for j in range(4)]
                                if policy.startswith('budget_guard'):
                                    i,eligible=guarded_choice(scores,counts,rng);diagnostic.update(guard_band_seconds=.005,eligible=eligible)
                                else:i=min(range(4),key=lambda j:(scores[j],rng.random()))
                                diagnostic.update(groups=groups,jobs=jobs)
                        else:i=min(range(4),key=lambda j:((counts[j]+1)*costs[j],rng.random()))
                        row=dict(id=n,intended=intended,dispatched=time.monotonic(),replica=i,indices=indices,
                            cost=costs[i],pending=counts,scores=scores,diagnostic=diagnostic,
                            queue_prediction=(counts[i]+1)*costs[i],
                            recent_latency_prediction=(counts[i]+1)*ewma[i])
                        pending[i][n]=row;rows.append(row)
                    router_cpu_ns+=time.thread_time_ns()-cpu_start
                    futures.append(clients.submit(complete,row,i,body,indices))
                    for j in targets:probe_futures.append(probes.submit(do_probe,j))
                for f in futures:f.result()
                for f in probe_futures:f.result()
                end=time.monotonic();coordinator_cpu=(time.process_time_ns()-main_cpu_start)/1e9
                after=[stat(p) for p in paths];success=[(r['finished']-r['intended'])*1000 for r in rows if r['ok']]
                root_after=feed.heartbeat if feed else None
                collector_cpu=(root_after['process_cpu_ns']-root_before['process_cpu_ns'])/1e9 if root_before and root_after else 0
                worker_cpu=sum(a['usage_usec']-b['usage_usec'] for a,b in zip(after,before))/1e6
                result=dict(seed=seed,policy=policy,offered=len(rows),completed=len(success),batch=args.batch,layout=args.layout,
                    period_ms=args.period_ms,load=args.load,p95_ms=q(success,.95),p99_ms=q(success,.99),mean_ms=statistics.mean(success) if success else None,
                    deadline_miss_fraction=sum(not r['ok'] or r['finished']-r['intended']>.15 for r in rows)/len(rows),
                    generator_lag_p99_ms=q([(r['http_start']-r['intended'])*1000 for r in rows],.99),
                    dispatch_lag_p99_ms=q([(r['dispatched']-r['intended'])*1000 for r in rows],.99),
                    fallback_fraction=fallbacks/len(rows),router_cpu_seconds=router_cpu_ns/1e9,coordinator_cpu_seconds=coordinator_cpu,
                    root_collector_cpu_seconds=collector_cpu,reader_cpu_seconds=(feed.cpu_ns-reader_before)/1e9 if feed else 0,
                    worker_cpu_seconds=worker_cpu,pipeline_cpu_seconds=coordinator_cpu+collector_cpu+worker_cpu,
                    elapsed_seconds=end-origin,prequal=dict(sent=pq.probes_sent,failed=pq.probes_failed,fallbacks=pq.fallbacks),
                    counter_deltas=[{k:a[k]-b[k] for k in b} for a,b in zip(after,before)],
                    limiting_counter_deltas={p.stat().st_ino:{k:stat(p)[k]-v for k,v in limiting_before[p.stat().st_ino].items()} for p in selected_paths})
                predicted_rows=[r for r in rows if r['ok'] and r['scores'] is not None]
                if predicted_rows:
                    # Prognostic accuracy on the dispatched path, not counterfactual
                    # latency on paths that were never executed.
                    result['prediction_mae_ms']={key:statistics.mean(abs(pred(r)-(r['finished']-r['dispatched']))*1000 for r in predicted_rows)
                        for key,pred in [('quota',lambda r:r['scores'][r['replica']]),
                                         ('queue',lambda r:r['queue_prediction']),
                                         ('recent_latency',lambda r:r['recent_latency_prediction'])]}
                name=f'seed{seed}-{policy}'
                (out/f'{name}-requests.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in rows))
                if feed:
                    relevant=set(configuration)|{p.stat().st_ino for p in paths}
                    with feed.lock:
                        consumed=len(feed.rows);events=[e for e in feed.rows[feed_start:consumed] if e.get('cgid') in relevant or e.get('heartbeat')]
                    (out/f'{name}-events.jsonl').write_text(''.join(json.dumps(e)+'\n' for e in events))
                    with feed.lock:del feed.rows[:consumed]
                summary.append(result);(out/'summaries.json').write_text(json.dumps(summary,indent=2));print(json.dumps(result),flush=True)
        metadata['status']='complete'
    except BaseException as e:metadata.update(status='failed',error=repr(e));raise
    finally:
        for pool in pools:pool.shutdown(wait=True)
        cleanup=[]
        for name in units+slices:
            r=subprocess.run(['systemctl','--user','stop',name],capture_output=True,text=True);cleanup.append(dict(unit=name,returncode=r.returncode))
        metadata['cleanup']=cleanup
        if feed:feed.stop.set();feed.thread.join();metadata['feed_error']=feed.error
        thermal_stop.set();thermal_thread.join()
        (out/'thermal.jsonl').write_text(''.join(json.dumps(r)+'\n' for r in thermal))
        (out/'metadata.json').write_text(json.dumps(metadata,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',default='/home/nerona/edge-wasm-scheduler');p.add_argument('--output',required=True)
    p.add_argument('--data',default=str(ROOT/'results/mnist-test.npz'));p.add_argument('--events',default=str(ROOT/'results/live-events.jsonl'))
    p.add_argument('--mode',default=str(ROOT/'results/monitor-mode.txt'));p.add_argument('--source',choices=['events','none'],default='events')
    p.add_argument('--runtime',choices=['wasm','native'],default='wasm');p.add_argument('--layout',choices=['shared','independent','none'],default='shared')
    p.add_argument('--period-ms',type=int,default=100);p.add_argument('--batch',type=int,choices=[1,4],default=1)
    p.add_argument('--seconds',type=float,default=15);p.add_argument('--load',type=float,default=.75);p.add_argument('--seeds',nargs='+',type=int,default=[7101,7102,7103,7104,7105])
    p.add_argument('--policies',nargs='+',choices=['budget_compact','budget_guard','budget_guard_no_shared','ready_gate','least_queue','least_queue_monitor_on','group_work','least_work','least_work_monitor_on','latency','hcl_direct','prequal','budget_no_shared','budget'],default=['least_queue','group_work','least_work','latency','hcl_direct','prequal','budget_no_shared','budget'])
    p.add_argument('--pool-size',type=int,default=2);p.add_argument('--rprobe',type=float,default=3);p.add_argument('--rremove',type=float,default=1);p.add_argument('--probe-timeout',type=float,default=.05)
    args=p.parse_args()
    if not 0<args.load<=1.5 or args.seconds<=0 or args.period_ms<1:p.error('invalid experiment parameters')
    run(args)
