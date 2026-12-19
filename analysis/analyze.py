#!/usr/bin/env python3
"""Fixed paired analysis of the completed real-quota study."""
import collections
import csv
import hashlib
import json
import pathlib
import statistics
import sys
import numpy as np

ROOT=pathlib.Path(__file__).resolve().parents[1]
CELLS=['shared-100ms-batch1','shared-25ms-batch1','independent-100ms-batch1','shared-100ms-batch4']
LABELS={'shared-100ms-batch1':'Shared quota · 100 ms · 1 image',
        'shared-25ms-batch1':'Shared quota · 25 ms · 1 image',
        'independent-100ms-batch1':'Independent quotas · 100 ms · 1 image',
        'shared-100ms-batch4':'Shared quota · 100 ms · 4 images'}
POLICIES=['least_queue','group_work','latency','hcl_direct','prequal','budget_no_shared','budget']
NAMES={'least_queue':'Shortest queue','group_work':'Shared-quota queue control','latency':'Recent latency',
       'hcl_direct':'Direct-feedback HCL','prequal':'PReQuaL reproduction',
       'budget_no_shared':'Forecast: separate budgets','budget':'Forecast: shared budget',
       'least_queue_monitor_on':'Shortest queue + monitoring'}
NAMES['ready_gate']='Kernel readiness (current state only)'


def paired(rows,baseline,metric='p99_ms',candidate='budget'):
    a={r['seed']:r for r in rows if r['policy']==baseline}
    b={r['seed']:r for r in rows if r['policy']==candidate}
    seeds=sorted(a.keys()&b.keys())
    av=np.array([a[s][metric] for s in seeds]);bv=np.array([b[s][metric] for s in seeds])
    rng=np.random.default_rng(20261104);indices=rng.integers(0,len(seeds),(20000,len(seeds)))
    effects=100*(1-bv[indices].mean(axis=1)/av[indices].mean(axis=1))
    return dict(seeds=seeds,baseline_mean=float(av.mean()),candidate_mean=float(bv.mean()),
                improvement_percent=float(100*(1-bv.mean()/av.mean())),
                ci95_percent=[float(x) for x in np.quantile(effects,[.025,.975])],
                per_seed=[dict(seed=s,baseline=float(x),candidate=float(y)) for s,x,y in zip(seeds,av,bv)])


def main():
    study=ROOT/'results/heldout';out=ROOT/'analysis';out.mkdir(exist_ok=True)
    progress=json.loads((study/'progress.json').read_text())
    if progress['status']!='complete':raise RuntimeError('Refusing final analysis of an incomplete study')
    frozen=json.loads((study/'freeze.json').read_text())['sha256']
    assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in frozen.items())
    rows={};checks={};allrows=[]
    for name in progress['blocks']:
        directory=study/name
        checks[name]=json.loads((directory/'audit.json').read_text())
        if not checks[name]['passed']:raise RuntimeError(f'Raw audit failed: {name}')
        rows[name]=json.loads((directory/'summaries.json').read_text());allrows+=rows[name]
    extension_directories={name:ROOT/'results'/name for name in ['max-fan-primary','state-control','kernel-cost','state-control-batch4']}
    for name,directory in extension_directories.items():
        if not (directory/'audit.json').exists():continue
        checks[name]=json.loads((directory/'audit.json').read_text());assert checks[name]['passed']
        rows[name]=json.loads((directory/'summaries.json').read_text());allrows+=rows[name]
    comparisons={name:{base:paired(rows[name],base) for base in POLICIES if base!='budget'} for name in CELLS}
    # Add fixed metric to rows for the paired monitoring-cost analysis.
    for r in allrows:
        r['pipeline_cpu_ms_per_request']=r['pipeline_cpu_seconds']/r['offered']*1000
        r['monitor_process_core_fraction']=(r['reader_cpu_seconds']+r['root_collector_cpu_seconds'])/r['elapsed_seconds']
    overhead=paired(rows['monitoring'],'least_queue',metric='pipeline_cpu_ms_per_request',candidate='least_queue_monitor_on')
    overhead_latency=paired(rows['monitoring'],'least_queue',candidate='least_queue_monitor_on')
    extra={name:paired(rows[name],'least_queue') for name in ['unrestricted','longer-primary']}
    if 'max-fan-primary' in rows:extra['max-fan-primary']=paired(rows['max-fan-primary'],'least_queue')
    state_control=paired(rows['state-control'],'ready_gate') if 'state-control' in rows else None
    state_control_batch4=paired(rows['state-control-batch4'],'ready_gate') if 'state-control-batch4' in rows else None
    counters=[]
    for name,rs in rows.items():
        for r in rs:
            if r['policy'] not in ['budget','budget_no_shared','least_queue_monitor_on','ready_gate']:continue
            directory=extension_directories.get(name,study/name)
            path=directory/f"seed{r['seed']}-{r['policy']}-events.jsonl"
            groups=collections.defaultdict(list)
            for line in path.open():
                e=json.loads(line)
                if 'cgid' in e:groups[str(e['cgid'])].append(e)
            for gid,actual in r['limiting_counter_deltas'].items():
                ev=groups[gid]
                if len(ev)<2:continue
                observed=(ev[-1]['total_cpu_ns']-ev[0]['total_cpu_ns'])/1000
                if actual['usage_usec']:
                    counters.append(dict(cell=name,seed=r['seed'],policy=r['policy'],cgid=gid,
                        observed_usec=observed,actual_usec=actual['usage_usec'],
                        error_percent=100*(observed/actual['usage_usec']-1)))
    prediction={name:{k:statistics.mean(r['prediction_mae_ms'][k] for r in rows[name] if r['policy']=='budget')
                           for k in ['quota','queue','recent_latency']} for name in CELLS}
    from predictor import evaluate
    independent_prediction=evaluate(study)
    predictor_rows=[dict(seed=r['seed'],policy=k,error_ms=v) for r in independent_prediction['per_seed'] for k,v in r['mae_ms'].items()]
    independent_prediction['quota_error_reduction']={k:paired(predictor_rows,k,metric='error_ms',candidate='quota') for k in independent_prediction['mean_mae_ms'] if k!='quota'}
    readiness_causality=dict(decisions=0,missing_state_decisions=0,future_observations=0)
    for control_name in ['state-control','state-control-batch4']:
        if control_name not in rows:continue
        for path in extension_directories[control_name].glob('*-ready_gate-requests.jsonl'):
            for line in path.open():
                r=json.loads(line);d=r['diagnostic'];cutoff=d['observation_cutoff_ns'];readiness_causality['decisions']+=1
                if any(s is None for s in d['observations'].values()):readiness_causality['missing_state_decisions']+=1
                for s in d['observations'].values():
                    if s and any(s[k]>cutoff for k in ['ns','received_ns','delivered_ns']):readiness_causality['future_observations']+=1
        assert readiness_causality['future_observations']==0
    with np.load(ROOT/'results/mnist-test.npz') as archive:
        dataset={key:archive[key] for key in ['pixels','labels','predictions']}
    observed={};parity_errors=[];inconsistent=[]
    for name in rows:
        directory=extension_directories.get(name,study/name)
        for path in directory.glob('*-requests.jsonl'):
            for line in path.open():
                r=json.loads(line)
                if 'classes' not in r:continue
                for index,prediction_value in zip(r['indices'],r['classes']):
                    if index in observed and observed[index]!=prediction_value:inconsistent.append(index)
                    observed[index]=prediction_value
                    if prediction_value!=int(dataset['predictions'][index]):parity_errors.append(index)
    model_validation=dict(unique_test_images=len(observed),reference_parity_errors=sorted(set(parity_errors)),
        inconsistent_predictions=sorted(set(inconsistent)),
        observed_unique_image_accuracy=sum(value==int(dataset['labels'][index]) for index,value in observed.items())/len(observed),
        complete_test_set=len(observed)==len(dataset['labels']))
    result=dict(scope='Single-host real cgroup v2 CPU-quota study on trained MNIST Wasmtime inference',
        complete_runs=len(allrows),offered=sum(r['offered'] for r in allrows),completed=sum(r['completed'] for r in allrows),
        offered_images=sum(r['offered']*r['batch'] for r in allrows),validated_images=sum(r['completed']*r['batch'] for r in allrows),
        model_validation=model_validation,
        main_comparisons=comparisons,prediction_mae_ms=prediction,independent_prediction=independent_prediction,monitoring_pipeline_cpu=overhead,
        monitoring_p99=overhead_latency,extensions=extra,state_control=state_control,state_control_batch4=state_control_batch4,readiness_causality=readiness_causality,
        kernel_cost=kernel_cost(extension_directories['kernel-cost']),counter_validation=counters,audits=checks,
        confidence_interval='20,000 paired seed bootstrap resamples; percentile 95%; nominal, no multiplicity adjustment')
    (out/'results.json').write_text(json.dumps(result,indent=2))
    flat=[]
    for name,rs in rows.items():
        for r in rs:
            flat.append(dict(cell=name,**{k:r[k] for k in ['seed','policy','offered','completed','p95_ms','p99_ms','mean_ms',
                'deadline_miss_fraction','fallback_fraction','generator_lag_p99_ms','dispatch_lag_p99_ms',
                'worker_cpu_seconds','coordinator_cpu_seconds','root_collector_cpu_seconds','reader_cpu_seconds',
                'pipeline_cpu_ms_per_request','monitor_process_core_fraction']}))
    with (out/'runs.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=list(flat[0]));writer.writeheader();writer.writerows(flat)
    make_figures(rows,comparisons,prediction,out,study)
    make_environment_figure(out,study)
    make_model_figure(dataset,observed,out)
    if state_control:make_state_figure({name:rows[name] for name in ['state-control','state-control-batch4'] if name in rows},out)
    write_report(result,rows,out)
    print(json.dumps({k:result[k] for k in ['complete_runs','offered','completed']},indent=2))


def save(fig,out,name):
    fig.savefig(out/f'{name}.png',dpi=180,bbox_inches='tight')
    fig.savefig(out/f'{name}.svg',bbox_inches='tight')


def make_figures(rows,comparisons,prediction,out,study):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    hatches=['///','...','xx','\\\\','++','oo','']
    short=['Shortest\nqueue','Shared-quota\nqueue','Recent\nlatency','Direct\nHCL','PReQuaL\nreproduction','Forecast\nseparate','Forecast\nshared']
    fig,axes=plt.subplots(2,2,figsize=(16,10),layout='constrained')
    for ax,name in zip(axes.flat,CELLS):
        means=[statistics.mean(r['p99_ms'] for r in rows[name] if r['policy']==p) for p in POLICIES]
        bars=ax.bar(range(7),means,color='white',edgecolor='black',width=.7)
        for i,(bar,hatch,policy) in enumerate(zip(bars,hatches,POLICIES)):
            bar.set_hatch(hatch);bar.set_linewidth(2 if policy=='budget' else 1)
            values=[r['p99_ms'] for r in rows[name] if r['policy']==policy]
            ax.scatter(np.linspace(i-.16,i+.16,len(values)),values,c='black',s=12,zorder=4)
            ax.annotate(f'{means[i]:.1f}',(i,means[i]),xytext=(0,5),textcoords='offset points',ha='center',fontsize=8)
        individual=[r['p99_ms'] for r in rows[name]]
        ax.set_yscale('log');ax.set_ylim(bottom=max(.1,min(individual)/2),top=max(individual)*1.6)
        ax.set_xticks(range(7),short,fontsize=8);ax.set_ylabel('End-to-end p99 (ms; logarithmic scale)')
        ax.set_title(LABELS[name]);ax.grid(axis='y',alpha=.2)
    fig.suptitle('Real-quota MNIST routing: every policy and condition\nBars = mean of five run p99s; dots = individual seeds; lower is better',fontsize=15)
    save(fig,out,'01-all-policy-p99');plt.close(fig)
    fig,ax=plt.subplots(figsize=(11,5),layout='constrained')
    for i,name in enumerate(CELLS):
        c=comparisons[name]['least_queue'];v=c['improvement_percent'];lo,hi=c['ci95_percent']
        ax.errorbar(v,i,xerr=[[v-lo],[hi-v]],fmt='o',color='black',capsize=5)
        ax.annotate(f'  {v:+.1f}% [{lo:+.1f}, {hi:+.1f}]',(v,i),xytext=(8,10),textcoords='offset points',fontsize=9)
    ax.axvline(0,color='black',linestyle='--',linewidth=1);ax.set_yticks(range(4),[LABELS[n] for n in CELLS]);ax.invert_yaxis()
    ax.set_ylim(3.6,-.7);ax.set_xlabel('p99 reduction versus shortest queue (%)\nPositive = forecast improves; negative = forecast worsens')
    ax.set_title('Where the shared-budget forecast helps — and where it does not\nPaired seed bootstrap 95% intervals; five seeds per condition');ax.grid(axis='x',alpha=.2)
    save(fig,out,'02-conditional-effects');plt.close(fig)
    fig,ax=plt.subplots(figsize=(12,5),layout='constrained');x=np.arange(4)
    for j,(k,label,hatch) in enumerate([('queue','Queue-only estimate','///'),('recent_latency','Recent-latency estimate','...'),('quota','Quota-aware estimate','')]):
        ax.bar(x+(j-1)*.25,[prediction[n][k] for n in CELLS],width=.23,label=label,color='white',edgecolor='black',hatch=hatch)
    ax.set_xticks(x,[LABELS[n].replace(' · ','\n') for n in CELLS]);ax.set_yscale('log');ax.set_ylabel('Mean absolute delay error (ms; logarithmic scale)')
    ax.set_title('Does the quota signal predict delay better?\nAll estimates evaluated on the same successfully executed forecast-router requests')
    ax.legend();ax.grid(axis='y',alpha=.2);save(fig,out,'03-prediction-error');plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(13,5),layout='constrained')
    for j,policy in enumerate(['least_queue','least_queue_monitor_on']):
        selected=[r for r in rows['monitoring'] if r['policy']==policy];bottom=0
        for key,label,hatch in [('worker_cpu_seconds','Workers (includes WASM and sidecars)','///'),
                                ('coordinator_cpu_seconds','Coordinator (includes event reader)','...'),
                                ('root_collector_cpu_seconds','Root event collector','xx')]:
            value=statistics.mean(r[key]/r['offered']*1000 for r in selected)
            axes[0].bar(j,value,bottom=bottom,width=.6,color='white',edgecolor='black',hatch=hatch,label=label if j==0 else None);bottom+=value
        values=[r['p99_ms'] for r in selected]
        axes[1].scatter([j]*len(values),values,c='black',s=30)
        axes[1].plot([j-.15,j+.15],[statistics.mean(values)]*2,color='black',linewidth=2)
    for ax in axes:ax.set_xticks([0,1],['Monitoring detached','Monitoring attached']);ax.grid(axis='y',alpha=.2)
    axes[0].set_ylabel('Measured pipeline CPU (ms per offered request)');axes[0].legend(fontsize=8)
    axes[1].set_ylabel('Run p99 latency (ms)');fig.suptitle('Cost of monitoring with the routing policy held constant\nSame shortest-queue code, workload seeds and inference quotas; five paired runs',fontsize=13)
    save(fig,out,'04-monitoring-cost');plt.close(fig)
    # Fixed seed and fixed entire duration; no visually favourable interval selection.
    fig,axes=plt.subplots(2,1,figsize=(12,7),sharex=True,layout='constrained')
    for policy,style,marker,label in [('least_queue','--','o','Shortest queue'),('budget','-','s','Shared-budget forecast')]:
        request_file=study/'longer-primary'/f'seed7121-{policy}-requests.jsonl'
        requests=[json.loads(line) for line in request_file.open()]
        origin=requests[0]['intended'];bins=collections.defaultdict(list)
        completions=collections.Counter()
        for r in requests:
            if r['ok']:
                bins[int(r['intended']-origin)].append((r['finished']-r['intended'])*1000)
                completions[int(r['finished']-origin)]+=1
        ts=sorted(bins);ys=[float(np.quantile(bins[t],.99,method='higher')) for t in ts]
        axes[0].plot(ts,ys,style,marker=marker,markevery=3,color='black',label=label,linewidth=1.5)
        ts=range(max(completions)+1);axes[1].plot(ts,[completions[t] for t in ts],style,marker=marker,markevery=3,color='black',label=label)
    axes[0].set_ylabel('p99 within each arrival-second (ms)');axes[1].set_ylabel('Successful completions per second');axes[1].set_xlabel('Seconds from first intended arrival')
    for ax in axes:ax.legend();ax.grid(alpha=.2)
    fig.suptitle('Longer real-quota MNIST run (fixed seed 7121, whole run)\nSolid squares = forecast; dashed circles = shortest queue',fontsize=14)
    save(fig,out,'05-longer-run');plt.close(fig)


def write_report(result,rows,out):
    primary=result['main_comparisons'][CELLS[0]]['least_queue']
    lo,hi=primary['ci95_percent'];effect=primary['improvement_percent']
    verdict=('The frozen primary comparison supports a local latency advantage.' if lo>0 else
             'The frozen primary comparison does not establish a reliable local latency advantage.')
    text=[f'# Real CPU-quota routing on MNIST — results\n\n{verdict}\n',
        '**Environment qualification:** the first main block overlapped the user’s separate Flutter/Gradle project, and a laptop thermal sensor reached 96°C. At the user’s request both fans were changed from automatic to maximum during the second block. The original data are retained, but the first block is not clean controlled evidence and cooling differences must not be credited to routing. Later blocks and the separately declared maximum-fan validation have a different environment. See the environment figure and raw diagnostics.\n',
        f"The shared-budget forecast changed mean run p99 from **{primary['baseline_mean']:.2f} ms to {primary['candidate_mean']:.2f} ms** versus shortest queue: **{effect:+.1f}% reduction**, paired seed-bootstrap 95% interval **[{lo:+.1f}%, {hi:+.1f}%]**. Positive percentages mean lower latency; negative percentages mean worse latency. This is the prespecified primary comparison, not the largest observed gain.\n",
        f"Completed **{result['completed']:,}/{result['offered']:,}** offered requests across **{result['complete_runs']}** frozen runs. Each request executed the same trained MNIST model in Wasmtime. There are no artificial pauses and no 3,000-ms failure penalties in these latency figures.\n",
        '## Conditions and all controls\n\nFour replicas run on different physical cores of one laptop. In shared layout, each pair shares 50 ms of CPU per 100-ms period (12.5 ms per 25-ms period in the shorter-period cell). Independent layout gives each replica 25 ms per 100 ms. Both allocate one CPU in aggregate to workers. These are CPU-time limits, not four independent machines. All policies have identical inference quotas and coordinator affinity. Extra coordinator/collector CPU is measured and is not free.\n',
        '| Condition | Control | Control mean p99 (ms) | Forecast mean p99 (ms) | Reduction (%) | Paired 95% interval (%) |\n|---|---|---:|---:|---:|---|']
    for name in CELLS:
        for policy in POLICIES[:-1]:
            c=result['main_comparisons'][name][policy];a,b=c['ci95_percent']
            text.append(f"| {LABELS[name]} | {NAMES[policy]} | {c['baseline_mean']:.2f} | {c['candidate_mean']:.2f} | {c['improvement_percent']:+.1f} | [{a:+.1f}, {b:+.1f}] |")
    text+=['\nIntervals resample five independent workload seeds, not individual requests. They are nominal intervals with no adjustment for the many secondary comparisons. The control with the best observed mean per cell is descriptive; it is not substituted for the frozen primary control. PReQuaL here is an algorithm reproduction on Python HTTP with four replicas, not a measurement of Google’s production implementation.\n',
           '![All policies, with patterns and individual seeds](01-all-policy-p99.png)\n',
           '![Conditional effects](02-conditional-effects.png)\n',
           '## What the new mechanism contributes\n\nThe quota forecast uses delivered kernel runtime/refill events. It predicts how all queued work will consume each shared ancestor’s remaining CPU budget before the next refill. The separate-budget ablation uses the same signals but gives each sibling its own budget copy. Its comparisons above isolate shared accounting more closely than a comparison against default routing does. A positive primary result alone does not establish that this ablation contributes.\n',
           '| Condition | Quota MAE (ms) | Queue-only MAE (ms) | Recent-latency MAE (ms) |\n|---|---:|---:|---:|']
    for name,v in result['prediction_mae_ms'].items():text.append(f"| {LABELS[name]} | {v['quota']:.3f} | {v['queue']:.3f} | {v['recent_latency']:.3f} |")
    text+=['\nThese error measurements compare predictions on the same successfully executed routes under the forecast policy. They do not reveal what latency would have occurred on an unchosen route.\n',
           '![Prediction error](03-prediction-error.png)\n',
           '### Prediction with routing held constant\n',
           'An additional prognostic analysis was defined before the monitoring block ran. It reconstructs outstanding requests and kernel observations delivered before each shortest-queue decision. Quota, queue and latency estimates are compared against the same executed outcome; the quota predictor did not choose these paths. This reduces the concern that good forecast-policy errors merely reflect avoiding difficult requests.\n',
           '| Predictor | Mean absolute error (ms) | Quota error reduction versus this predictor (%) | Paired 95% interval (%) |\n|---|---:|---:|---|']
    for k,v in result['independent_prediction']['mean_mae_ms'].items():
        c=result['independent_prediction']['quota_error_reduction'].get(k)
        text.append(f"| {k} | {v:.3f} | {c['improvement_percent']:+.1f} | [{c['ci95_percent'][0]:+.1f}, {c['ci95_percent'][1]:+.1f}] |" if c else f'| {k} | {v:.3f} | — | — |')
    text +=[f"\nCoverage: {result['independent_prediction']['coverage']*100:.2f}% of shortest-queue monitoring-on requests. Missing initial/stale event state is excluded equally for all estimates and recorded by seed. Pending-work reconstruction must match every stored online queue count exactly. Raw recent latency and RIF-conditioned recent latency are included so a weak multiplication rule is not the only latency comparator.\n",
           '## Monitoring overhead\n']
    c=result['monitoring_pipeline_cpu'];a,b=c['ci95_percent']
    text.append(f"With shortest-queue routing held constant, monitoring changed measured pipeline CPU from **{c['baseline_mean']:.3f} to {c['candidate_mean']:.3f} CPU-ms/request**: **{-c['improvement_percent']:+.1f}% CPU increase**, paired interval **[{-b:+.1f}%, {-a:+.1f}%]**. Pipeline CPU sums worker cgroup CPU, coordinator process CPU (already including the reader), and collector process CPU. The reader must not be added twice.\n")
    on=[r for r in rows['monitoring'] if r['policy']=='least_queue_monitor_on'];off=[r for r in rows['monitoring'] if r['policy']=='least_queue']
    text.append(f"Collector plus reader consumed an average **{statistics.mean(r['monitor_process_core_fraction'] for r in on)*100:.2f}% of one CPU** attached, versus **{statistics.mean(r['monitor_process_core_fraction'] for r in off)*100:.2f}%** detached. This is process overhead, not a complete measurement of BPF execution on unrelated host tasks. The latency and worker CPU on/off comparisons capture additional effects but remain noisy on a shared laptop. Four replicas do not demonstrate monitoring scalability.\n")
    c=result['monitoring_p99'];a,b=c['ci95_percent']
    text.append(f"Monitoring’s paired p99 reduction was **{c['improvement_percent']:+.1f}% [{a:+.1f}, {b:+.1f}]**; a negative reduction means a latency increase.\n")
    if result['kernel_cost']:
        k=result['kernel_cost']
        text.append(f"A separate instrumented diagnostic measured the four BPF programs’ kernel execution time over {len(k['runs'])} monitored runs. Mean BPF program-body cost was **{k['mean_core_fraction']*100:.3f}% of one CPU**, including callbacks on unrelated host tasks that are filtered out of the event stream. Run-time statistics perturb this diagnostic and were enabled only after the main comparisons. This kernel CPU overlaps some worker CPU, so it must not be added again to the pipeline totals. The temporary statistics handle was released: **{k['stats_fd_released']}**.\n")
    text+=['![Monitoring costs](04-monitoring-cost.png)\n','## Longer and unrestricted checks\n']
    for name,c in result['extensions'].items():
        a,b=c['ci95_percent'];text.append(f"- {name}: shortest-queue mean p99 **{c['baseline_mean']:.2f} ms**, forecast **{c['candidate_mean']:.2f} ms**; reduction **{c['improvement_percent']:+.1f}% [{a:+.1f}, {b:+.1f}]**, {len(c['seeds'])} paired seeds.")
    text+=['\nThe longer comparison has only two paired seeds; its interval is especially limited. The unrestricted check tests whether the extra machinery is useful without the quota bottleneck.\n',
           '![Full longer-run timeline](05-longer-run.png)\n']
    if result['state_control']:
        c=result['state_control'];a,b=c['ci95_percent']
        text += ['## Does forecasting add more than current kernel readiness?\n',
            f"In the separate, prospectively declared state-control extension, current-state readiness mean p99 was **{c['baseline_mean']:.2f} ms**, versus **{c['candidate_mean']:.2f} ms** for the quota forecast: **{c['improvement_percent']:+.1f}% reduction [{a:+.1f}%, {b:+.1f}%]**, across five paired seeds.\n",
            'The readiness control uses the same delivered kernel feed and chooses shortest queue among replicas whose quota ancestors are currently unthrottled on that CPU. If all are throttled it chooses shortest queue. It does not inspect remaining budget or future refill time. This is a same-feed control, not a reproduction of an entire published runtime or a fully optimized readiness-only observer. The separate harness adds this policy while preserving the original forecast implementation. It does not replace the original frozen matrix.\n',
            '![Current readiness versus forecasting](08-current-state-control.png)\n']
        if result['state_control_batch4']:
            c=result['state_control_batch4'];a,b=c['ci95_percent']
            text.append(f"For real four-image batches the same readiness control mean p99 was **{c['baseline_mean']:.2f} ms**, versus forecast **{c['candidate_mean']:.2f} ms**: **{c['improvement_percent']:+.1f}% reduction [{a:+.1f}%, {b:+.1f}%]**, five new paired seeds. This second comparison was declared before its data and began only after kernel run-time instrumentation was released. Both batch sizes are retained.\n")
    text+=['## Correctness, validity and MNIST\n']
    errors=[abs(v['error_percent']) for v in result['counter_validation']]
    text.append(f"All {len(result['audits'])} block audits passed workload parity, timing, count and future-observation checks. Event CPU deltas versus cgroup counters had median absolute discrepancy **{statistics.median(errors):.3f}%**, maximum **{max(errors):.3f}%**, across {len(errors)} monitored group/run windows. Windows have slightly different edge timestamps, so this is an accounting consistency check rather than an exact synchronized counter oracle.\n")
    text+=['![Environment and cooling change](06-environment.png)\n',
        'The host diagnostic monitor started after the earlier overlapping build was discovered. An absence of Java CPU activity in that later log cannot establish that the earlier block was quiet. Sensor curves show association, not proof that thermal throttling caused any particular latency spike. Maximum fans reduce heat; they do not isolate the benchmark from another project.\n',
        'The real workload is a trained 784–512–256–10 MNIST MLP, 535,818 parameters, with **96.89% test accuracy on 10,000 labeled images**. Each response is checked against the model reference. Single-image and four-image batches are genuine inference work; the four-image case is not a second independently trained model. MNIST is a practical prototype demonstration, not evidence that the scheduler generalizes to large production models.\n',
        f"The frozen study validated {result['validated_images']:,} image responses across batch requests. Actual responses covered {result['model_validation']['unique_test_images']:,} distinct test images, with {len(result['model_validation']['reference_parity_errors'])} reference-parity disagreements and {len(result['model_validation']['inconsistent_predictions'])} inconsistent predictions across repeated calls. Unique observed-image accuracy against labels was {result['model_validation']['observed_unique_image_accuracy']*100:.2f}%.\n",
        '![Fixed first 32 MNIST test images](07-mnist-examples.png)\n',
        'Limits: one physical host, one trained model, short main runs and five seeds, Python transport, dynamic clock/thermal state, approximate quota state with per-CPU residual slices, and conservative charging of the full CPU cost of active requests. Sampled thermal/frequency logs are retained. There is no independent-device validation yet. No guarantee of novelty or publication acceptance follows from these numbers.\n',
        '## Evidence and reproduction\n\nSee [the frozen protocol](../PROTOCOL.md), [all run metrics](runs.csv), [machine-readable analysis](results.json), and `../results/heldout/` for raw per-request outcomes, delivered events, source snapshots, actual quota configurations, thermal logs, audits and cleanup records. `freeze.json` covers experiment source, observer binaries and protocol. The source was not tuned on held-out results. Development and failed technical attempts remain in `../results/`.\n\nFrom the artifact root, run the observer with `bash src/start-observer.sh`, then use the frozen `src/run.py` commands captured in each metadata file on a compatible cgroup-v2 Linux host. `src/study.py` intentionally refuses to overwrite its original study directory. The model/runtime paths are recorded rather than silently downloaded.\n']
    (out/'REPORT.md').write_text('\n'.join(text))


def make_environment_figure(out,study):
    import matplotlib.pyplot as plt
    samples=[]
    for d in study.iterdir():
        if d.is_dir() and (d/'thermal.jsonl').exists():samples.extend(json.loads(x) for x in (d/'thermal.jsonl').open())
    if not samples:return
    samples.sort(key=lambda r:r['at']);origin=samples[0]['at']
    fig,axes=plt.subplots(4,1,figsize=(12,10),sharex=True,layout='constrained')
    for key,label,style in [('/sys/class/thermal/thermal_zone0/temp','ACPI thermal zone','-'),('/sys/class/thermal/thermal_zone1/temp','Wireless thermal zone','--')]:
        rs=[r for r in samples if key in r['thermal']]
        axes[0].plot([(r['at']-origin)/60 for r in rs],[r['thermal'][key]/1000 for r in rs],style,color='black',label=label)
    axes[0].set_ylabel('Temperature (°C)');axes[0].legend(fontsize=8)
    rs=[r for r in samples if r['frequency_khz']]
    axes[1].plot([(r['at']-origin)/60 for r in rs],[statistics.median(r['frequency_khz'].values())/1000 for r in rs],color='black',linewidth=.7)
    axes[1].set_ylabel('Median worker-core\nfrequency (MHz; sampled)')
    diagnostics=ROOT/'results/host-diagnostics.jsonl'
    if diagnostics.exists():
        ds=[json.loads(line) for line in diagnostics.open()]
        for key,label,style in [('/sys/devices/platform/hp-wmi/hwmon/hwmon6/fan1_input','Fan 1','-'),('/sys/devices/platform/hp-wmi/hwmon/hwmon6/fan2_input','Fan 2','--')]:
            rs=[r for r in ds if key in r['hardware']]
            axes[2].plot([(r['monotonic_ns']/1e9-origin)/60 for r in rs],[r['hardware'][key] for r in rs],style,color='black',label=label)
        axes[3].plot([(r['monotonic_ns']/1e9-origin)/60 for r in ds],[sum(p['cores'] for p in r['active_processes'] if p['name']=='java') for r in ds],color='black')
    axes[2].set_ylabel('Fan speed (RPM)');axes[2].legend(fontsize=8)
    axes[3].set_ylabel('Unrelated Java CPU\n(cores in each interval)');axes[3].set_xlabel('Minutes from first study temperature sample')
    deviation=json.loads((ROOT/'results/environment-deviation.json').read_text());transition=(deviation['verified_at_monotonic_ns']/1e9-origin)/60
    for ax in axes:ax.axvline(transition,color='black',linestyle=':',linewidth=1);ax.grid(alpha=.2)
    axes[0].annotate('Maximum fan mode verified',(transition,axes[0].get_ylim()[1]),xytext=(5,-18),textcoords='offset points',fontsize=9)
    fig.suptitle('Host conditions changed during the study\nFan/Java diagnostics begin later; the unrecorded earlier interval is not evidence of zero load',fontsize=14)
    save(fig,out,'06-environment');plt.close(fig)


def make_model_figure(dataset,observed,out):
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(4,8,figsize=(14,8),layout='constrained')
    for index,ax in enumerate(axes.flat):
        ax.imshow(dataset['pixels'][index].reshape(28,28),cmap='gray',vmin=0,vmax=255)
        label=int(dataset['labels'][index]);pred=observed.get(index)
        title=f'Label {label} | WASM {pred}' if pred is not None else f'Label {label} | not observed'
        if pred is not None and pred!=label:title+='\nINCORRECT'
        ax.set_title(title,fontsize=8,fontweight='bold' if pred!=label else 'normal');ax.set_xticks([]);ax.set_yticks([])
    fig.suptitle('The application: genuine MNIST recognition in Wasmtime\nFixed first 32 test images; predictions taken from actual experiment responses',fontsize=14)
    save(fig,out,'07-mnist-examples');plt.close(fig)


def make_state_figure(blocks,out):
    import matplotlib.pyplot as plt
    fig,axes=plt.subplots(1,len(blocks),figsize=(9*len(blocks),5),layout='constrained',squeeze=False)
    for ax,(name,rows) in zip(axes.flat,blocks.items()):
        for i,(policy,hatch) in enumerate([('least_queue','///'),('ready_gate','...'),('budget','')]):
            values=[r['p99_ms'] for r in rows if r['policy']==policy]
            ax.bar(i,statistics.mean(values),color='white',edgecolor='black',hatch=hatch,width=.65)
            ax.scatter(np.linspace(i-.15,i+.15,len(values)),values,color='black',s=25,zorder=3)
        ax.set_xticks(range(3),['Shortest queue','Current kernel\nreadiness only','Future service forecast\nwith shared budgets'])
        ax.set_ylabel('End-to-end run p99 (ms; lower is better)');ax.grid(axis='y',alpha=.2)
        ax.set_title('4 images/request' if name.endswith('batch4') else '1 image/request')
    fig.suptitle('Is the gain more than avoiding a currently throttled CPU?\nSeparate maximum-fan extensions; bars = five-run means, dots = individual seeds')
    save(fig,out,'08-current-state-control');plt.close(fig)


def kernel_cost(directory):
    if not (directory/'summaries.json').exists():return None
    samples=collections.defaultdict(list);released=False
    for line in (ROOT/'results/bpf-stats.jsonl').open():
        s=json.loads(line)
        if s.get('stats_fd_released'):released=True
        if 'name' in s:samples[s['name']].append(s)
    if set(samples)!=set(['on_throttle','on_unthrottle','on_refill','on_runtime']):raise RuntimeError('Missing kernel program cost samples')
    runs=[]
    for summary in json.loads((directory/'summaries.json').read_text()):
        path=directory/f"seed{summary['seed']}-{summary['policy']}-requests.jsonl"
        requests=[json.loads(line) for line in path.open()]
        start=requests[0]['intended']*1e9;end=max(r['finished'] for r in requests)*1e9
        details={}
        for name,ss in samples.items():
            if not ss[0]['ns']<=start<end<=ss[-1]['ns']:raise RuntimeError('Kernel statistics do not bracket measurement window')
            x=[s['ns'] for s in ss];runtime=np.interp([start,end],x,[s['run_time_ns'] for s in ss]);counts=np.interp([start,end],x,[s['run_cnt'] for s in ss])
            details[name]=dict(cpu_seconds=float((runtime[1]-runtime[0])/1e9),calls=float(counts[1]-counts[0]))
        elapsed=(end-start)/1e9
        runs.append(dict(seed=summary['seed'],elapsed_seconds=elapsed,programs=details,
                         core_fraction=sum(d['cpu_seconds'] for d in details.values())/elapsed))
    return dict(runs=runs,mean_core_fraction=statistics.mean(r['core_fraction'] for r in runs),stats_fd_released=released,
                method='BPF_STATS_RUN_TIME handle; cumulative program runtime interpolated at request-window boundaries; diagnostic separate from main study')


if __name__=='__main__':main()
