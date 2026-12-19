#!/usr/bin/env python3
"""Analyze the separately frozen revision; preserve the original study verdict."""
import collections
import hashlib
import json
import pathlib
import statistics
import sys
import numpy as np

ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent/'analysis'))
from analyze import paired

BLOCKS=['shared-batch1','shared-batch4','independent','unrestricted']
POLICIES=['least_queue','ready_gate','budget_compact','budget_guard_no_shared','budget_guard']
NAMES={'least_queue':'Shortest queue','ready_gate':'Current kernel readiness','budget_compact':'Forecast without tolerance',
       'budget_guard_no_shared':'Tolerance, separate budgets','budget_guard':'Tolerance, shared budget'}
LABELS={'shared-batch1':'Shared quotas · 1 image · five seeds','shared-batch4':'Shared quotas · 4 images · five seeds',
        'independent':'Independent quotas · 1 image · three seeds','unrestricted':'No CPU quota · three seeds',
        'confirmation-batch4':'Fresh confirmation · 4 images · 30 seconds · five seeds'}


def main():
    assert json.loads((ROOT/'results/progress.json').read_text())['status']=='complete'
    frozen=json.loads((ROOT/'results/freeze.json').read_text())['sha256']
    assert all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in frozen.items())
    if (ROOT/'results/confirmation-progress.json').exists():
        confirmation=json.loads((ROOT/'results/confirmation-progress.json').read_text())
        assert confirmation['status']=='complete'
        assert hashlib.sha256((ROOT/'CONFIRMATION.md').read_bytes()).hexdigest()==confirmation['plan_sha256']
        assert hashlib.sha256((ROOT/'analysis/confirm_study.py').read_bytes()).hexdigest()==confirmation['runner_sha256']
        if 'confirmation-batch4' not in BLOCKS:BLOCKS.append('confirmation-batch4')
    blocks={};audits={};decisions={};observed={};parity_errors=set()
    with np.load(ROOT/'results/mnist-test.npz') as a:
        expected=a['predictions'];labels=a['labels']
    for name in BLOCKS:
        directory=ROOT/'results'/name;rows=json.loads((directory/'summaries.json').read_text());blocks[name]=rows
        audits[name]=json.loads((directory/'audit.json').read_text());assert audits[name]['passed']
        for r in rows:r['cpu_ms_per_request']=r['pipeline_cpu_seconds']/r['offered']*1000
        details={}
        for policy in sorted(set(r['policy'] for r in rows)):
            idle=collections.Counter();total=0;forecasted=0;exclusions=0;shortest_excluded=0
            for path in directory.glob(f'*-{policy}-requests.jsonl'):
                for line in path.open():
                    r=json.loads(line);total+=1
                    if max(r['pending'])==0:idle[r['replica']]+=1
                    for index,value in zip(r['indices'],r.get('classes',[])):
                        if value!=int(expected[index]):parity_errors.add(index)
                        if index in observed:assert observed[index]==value
                        observed[index]=value
                    d=r['diagnostic']
                    if r['scores'] is None:continue
                    forecasted+=1;eligible=d.get('eligible',list(range(4)))
                    if len(eligible)<4:exclusions+=1
                    shortest=min(r['pending']);excluded=[i for i in range(4) if r['pending'][i]==shortest and i not in eligible]
                    if excluded:shortest_excluded+=1
            details[policy]=dict(requests=total,forecasted=forecasted,idle_decisions=sum(idle.values()),idle_distribution=dict(idle),
                forecast_exclusion_fraction=exclusions/total,excludes_a_shortest_queue_fraction=shortest_excluded/total)
        decisions[name]=details
    comparisons={}
    for name,rows in blocks.items():
        comparisons[name]={base:paired(rows,base,candidate='budget_guard') for base in sorted(set(r['policy'] for r in rows)) if base!='budget_guard'}
    cpu={name:{base:paired(rows,base,metric='cpu_ms_per_request',candidate='budget_guard') for base in ['least_queue','ready_gate'] if any(r['policy']==base for r in rows)} for name,rows in blocks.items()}
    allrows=[r for rows in blocks.values() for r in rows]
    result=dict(scope='New version, fresh held-out seeds, unchanged real MNIST Wasmtime application and kernel observer',
        runs=len(allrows),offered=sum(r['offered'] for r in allrows),completed=sum(r['completed'] for r in allrows),
        offered_images=sum(r['offered']*r['batch'] for r in allrows),comparisons=comparisons,cpu_comparisons=cpu,
        decisions=decisions,audits=audits,run_metrics=blocks,model=dict(unique_images=len(observed),reference_disagreements=sorted(parity_errors),
        accuracy=sum(v==int(labels[k]) for k,v in observed.items())/len(observed)),
        original_study='../../analysis/REPORT.md',interval_method='20,000 paired-seed bootstrap resamples, nominal95%, no multiplicity adjustment')
    (ROOT/'analysis/results.json').write_text(json.dumps(result,indent=2))
    figures(blocks,comparisons)
    report(result,blocks)
    print(json.dumps({k:result[k] for k in ['runs','offered','completed']},indent=2))


def figures(blocks,comparisons):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False})
    fig,axes=plt.subplots(2,2,figsize=(15,10),layout='constrained')
    for ax,(name,rows) in zip(axes.flat,blocks.items()):
        policies=[p for p in POLICIES if any(r['policy']==p for r in rows)]
        for i,policy in enumerate(policies):
            values=[r['p99_ms'] for r in rows if r['policy']==policy];mean=statistics.mean(values)
            ax.bar(i,mean,width=.65,color='white',edgecolor='black',hatch=['///','...','xx','oo',''][POLICIES.index(policy)],linewidth=2 if policy=='budget_guard' else 1)
            ax.scatter(np.linspace(i-.15,i+.15,len(values)),values,color='black',s=20,zorder=4)
            ax.annotate(f'{mean:.1f}',(i,mean),xytext=(0,6),textcoords='offset points',ha='center',fontsize=9)
        ax.set_xticks(range(len(policies)),[NAMES[p].replace(' ','\n',1) for p in policies],fontsize=8)
        ax.set_ylabel('Mean run p99 (ms; lower is better)');ax.set_title(LABELS[name]);ax.grid(axis='y',alpha=.2)
        ax.set_ylim(top=max(r['p99_ms'] for r in rows)*1.25)
    fig.suptitle('Revised router: all controls, all conditions, fresh seeds\nBars = mean of run p99s; dots = individual complete runs',fontsize=15)
    save(fig,'01-revised-all-controls');plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(14,6),layout='constrained')
    for ax,name in zip(axes,['shared-batch1','shared-batch4']):
        for i,base in enumerate(['least_queue','ready_gate','budget_compact','budget_guard_no_shared']):
            c=comparisons[name][base];v=c['improvement_percent'];lo,hi=c['ci95_percent']
            ax.errorbar(v,i,xerr=[[v-lo],[hi-v]],fmt='o',color='black',capsize=4)
            ax.annotate(f'{v:+.1f}% [{lo:+.1f}, {hi:+.1f}]',(v,i),xytext=(5,10),textcoords='offset points',fontsize=8)
        ax.axvline(0,color='black',linestyle='--');ax.set_yticks(range(4),[NAMES[p] for p in ['least_queue','ready_gate','budget_compact','budget_guard_no_shared']]);ax.invert_yaxis();ax.set_ylim(3.6,-.7)
        ax.set_xlabel('p99 reduction with tolerance + shared budgets (%)\nPositive = better; negative = worse');ax.set_title(LABELS[name]);ax.grid(axis='x',alpha=.2)
    fig.suptitle('Does the revision beat strong controls, and does shared accounting matter?\nPaired seed-bootstrap 95% intervals; five seeds per comparison',fontsize=13)
    save(fig,'02-revised-effects');plt.close(fig)
    if 'confirmation-batch4' in blocks:
        name='confirmation-batch4';rows=blocks[name]
        fig,axes=plt.subplots(1,2,figsize=(14,6),layout='constrained')
        policies=['least_queue','ready_gate','budget_guard_no_shared','budget_guard']
        for i,policy in enumerate(policies):
            values=[r['p99_ms'] for r in rows if r['policy']==policy]
            axes[0].bar(i,statistics.mean(values),color='white',edgecolor='black',hatch=['///','...','oo',''][i])
            axes[0].scatter(np.linspace(i-.12,i+.12,len(values)),values,color='black',s=25,zorder=4)
        axes[0].set_xticks(range(4),[NAMES[p].replace(' ','\n',1) for p in policies],fontsize=9)
        axes[0].set_ylabel('Mean run p99 (ms; lower is better)');axes[0].grid(axis='y',alpha=.2)
        for i,base in enumerate(policies[:-1]):
            c=comparisons[name][base];v=c['improvement_percent'];lo,hi=c['ci95_percent']
            axes[1].errorbar(v,i,xerr=[[v-lo],[hi-v]],fmt='o',color='black',capsize=4)
            axes[1].annotate(f'{v:+.1f}% [{lo:+.1f}, {hi:+.1f}]',(v,i),xytext=(5,10),textcoords='offset points',fontsize=9)
        axes[1].axvline(0,color='black',linestyle='--');axes[1].set_yticks(range(3),[NAMES[p] for p in policies[:-1]])
        axes[1].set_ylim(2.6,-.7);axes[1].set_xlabel('p99 reduction (%) with shared-budget forecast\nPositive = better; nominal paired 95% intervals');axes[1].grid(axis='x',alpha=.2)
        fig.suptitle('Fresh-seed confirmation of the four-image condition\nFive new seeds · 30 measured seconds per run · unchanged router',fontsize=14)
        save(fig,'03-fresh-confirmation');plt.close(fig)


def save(fig,name):
    out=ROOT/'analysis'
    fig.savefig(out/f'{name}.png',dpi=180,bbox_inches='tight');fig.savefig(out/f'{name}.svg',bbox_inches='tight')


def report(result,blocks):
    primary=result['comparisons']['shared-batch1']['least_queue'];lo,hi=primary['ci95_percent']
    text=['# Revised real-quota MNIST router\n',
        f"Primary fresh-seed comparison: shortest queue mean run p99 **{primary['baseline_mean']:.2f} ms**, guarded shared-budget forecast **{primary['candidate_mean']:.2f} ms**; reduction **{primary['improvement_percent']:+.1f}%**, paired 95% interval **[{lo:+.1f}%, {hi:+.1f}%]**.\n",
        f"Completed **{result['completed']:,}/{result['offered']:,}** requests in **{result['runs']}** new held-out runs. **{result['offered_images']:,}** MNIST images were offered; actual responses covered **{result['model']['unique_images']:,}** distinct test images with **{len(result['model']['reference_disagreements'])}** reference disagreements. This is the same trained model and observer as the [original 206-run study](../../analysis/REPORT.md).\n",
        'The original version did not establish a reliable gain against strong controls. It is retained with all failures, regressions and environment qualifications. This follow-up addresses measured traffic concentration and excessive simulation work. It does not rewrite those results or establish publication novelty.\n',
        '## Overnight interruption\n\nThe user requested a pause after the first shared-quota block completed. Its five complete seed pairs are retained. The incomplete four-image block, observer log, host diagnostics and progress file are archived with `.paused` suffixes. The entire four-image block was restarted with its original seed list and parameters, then the remaining controls ran. Frozen source hashes were verified before resuming. Partial runs are retained as interruption evidence and excluded from the completed-block comparisons; no completed block was chosen according to its outcome.\n',
        'The auxiliary host-process/fan logger also exited with SIGTERM during the resumed session; its cause is unknown. Its partial log is retained as `host-diagnostics.resume-part1.jsonl`, and the gap/restart are documented in `host-diagnostics-gap.json`. The frozen per-block thermal/frequency monitor and quota-event observer continued. The missing auxiliary samples cannot establish that the host was idle or its fans/temperature constant. The auxiliary logger was restarted during confirmation.\n',
        '## What changed\n\nQueued work is aggregated per lane without changing the service model’s predictions (2,400 randomized equivalence checks). Predictions within 5 ms of the minimum are treated as tied, with shortest queue and random ties deciding between them. The tolerance is motivated by 5 ms event coalescing; it is not a proven uncertainty bound. All policies avoid unused fallback computations, and the evidence recorder releases prefixes only after writing them. The new compact-only control separates these implementation changes from the tolerance rule. With no enforced quota, the guarded method selects shortest queue and detaches monitoring.\n',
        '## Every held-out comparison\n\n| Condition | Control | Control p99(ms) | Revised p99(ms) | Reduction(%) | Paired 95% interval(%) |\n|---|---|---:|---:|---:|---|']
    for name,cs in result['comparisons'].items():
        for policy,c in cs.items():
            a,b=c['ci95_percent'];text.append(f"| {LABELS[name]} | {NAMES[policy]} | {c['baseline_mean']:.2f} | {c['candidate_mean']:.2f} | {c['improvement_percent']:+.1f} | [{a:+.1f}, {b:+.1f}] |")
    text+=['\nPositive reduction means lower latency; negative means worse. Five shared-quota seeds and three negative-control seeds offer limited precision. Intervals resample complete paired seeds, not individual requests, and are nominal without multiple-comparison correction.\n',
           '![All revised conditions](01-revised-all-controls.png)\n','![Revised paired effects](02-revised-effects.png)\n',
           '## Completion, deadlines and load-generator delays\n\n| Condition | Policy | Completed/offered | Missed 150ms deadline (%) | Mean run generator p99(ms) | Mean run dispatch p99(ms) |\n|---|---|---:|---:|---:|---:|']
    for name,rows in blocks.items():
        for policy in POLICIES:
            rs=[r for r in rows if r['policy']==policy]
            if not rs:continue
            offered=sum(r['offered'] for r in rs);completed=sum(r['completed'] for r in rs)
            misses=sum(r['deadline_miss_fraction']*r['offered'] for r in rs)/offered*100
            text.append(f"| {LABELS[name]} | {NAMES[policy]} | {completed:,}/{offered:,} | {misses:.3f} | {statistics.mean(r['generator_lag_p99_ms'] for r in rs):.3f} | {statistics.mean(r['dispatch_lag_p99_ms'] for r in rs):.3f} |")
    text += ['\nLatency is measured from intended arrival through the actual response, including dispatch delay. Deadline fractions are request-weighted; generator and dispatch p99 columns average complete-run quantiles. No synthetic failure penalty is inserted.\n',
           '## CPU cost and mechanism activity\n\n| Condition | CPU control | Control CPU-ms/request | Revised CPU-ms/request | CPU increase(%) |\n|---|---|---:|---:|---:|']
    for name,cs in result['cpu_comparisons'].items():
        for policy,c in cs.items():text.append(f"| {LABELS[name]} | {NAMES[policy]} | {c['baseline_mean']:.3f} | {c['candidate_mean']:.3f} | {-c['improvement_percent']:+.1f} |")
    text += ['\nPipeline CPU includes workers, coordinator (already including the reader), and collector. Configured inference quotas and coordinator affinity are equal, but CPU actually consumed need not be. The unchanged observer’s earlier separate kernel diagnostic measured 2.26% of one CPU; the earlier full monitoring on/off comparison increased pipeline CPU 7.52%. Those are earlier observer measurements, not a fresh overhead measurement of this revision.\n',
        '| Condition | Guard excludes any route | Guard excludes a shortest queue | Idle-route counts(replicas0–3) |\n|---|---:|---:|---|']
    for name,details in result['decisions'].items():
        d=details['budget_guard'];text.append(f"| {LABELS[name]} | {d['forecast_exclusion_fraction']*100:.2f}% | {d['excludes_a_shortest_queue_fraction']*100:.2f}% | {d['idle_distribution']} |")
    text += ['\nExcluding a shortest queue shows that the forecast sometimes changes the queue-only candidate set. This is a recorded decision property, not proof of an unexecuted counterfactual outcome. The same-feed readiness control and separate-budget ablation remain necessary for attributing a gain.\n',
        '## Scope and evidence\n\nSingle Ryzen 7 5800H host, real cgroup-v2 quotas, actual MNIST Wasmtime inference, no artificial execution pauses or latency penalties. Two 50%-CPU parent budgets or four 25%-CPU independent budgets allocate one CPU in total to workers. The unrestricted control removes those caps. Batch four is four real images, not another trained model. Maximum fans were already active; host activity is recorded and the user’s other project is untouched. Other applications, including a browser, were active. Fixed worker affinity does not reserve those cores against other processes or isolate SMT siblings; these are shared-laptop measurements, not an exclusively reserved host.\n',
        'The earlier fixed-routing prognostic check found quota MAE 1.102 ms versus queue 1.342 ms and RIF-conditioned latency 1.790 ms at 99.62% coverage. Better delay estimates alone did not make the original router faster; this revision must earn any performance claim from the fresh comparisons above.\n',
        'See [the new frozen protocol](../PROTOCOL.md), `../results/freeze.json`, all per-request/event files and audits, and [machine-readable results](results.json). The original study, closest-method analysis and all negative controls remain in the parent artifact. No second physical machine was available. No claim of universal advantage, first-ever quota-aware routing, or journal acceptance is justified by this prototype alone.\n']
    if 'confirmation-batch4' in blocks:
        c=result['comparisons']['confirmation-batch4']['least_queue'];lo,hi=c['ci95_percent']
        text += ['## Fresh-seed confirmation\n',
            'The four-image benefit was a secondary discovery, not the original primary outcome. Before collecting confirmation outcomes, [a separate plan](../CONFIRMATION.md) fixed five fresh seeds, 30 seconds per policy, and unchanged sources, quotas and tolerance. Its declaration and plan/runner hashes are stored in `../results/confirmation-progress.json`. All 20 confirmation runs are included in the tables above.\n',
            f"Confirmation versus shortest queue: **{c['baseline_mean']:.2f} to {c['candidate_mean']:.2f} ms**, reduction **{c['improvement_percent']:+.1f}% [{lo:+.1f}%, {hi:+.1f}%]**. Fresh workload seeds on this same laptop are not independent hardware validation.\n",
            '![Fresh-seed confirmation](03-fresh-confirmation.png)\n']
    (ROOT/'analysis/REPORT.md').write_text('\n'.join(text))


if __name__=='__main__':main()
