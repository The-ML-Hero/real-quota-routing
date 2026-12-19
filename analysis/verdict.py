"""Write a compact verdict from both complete, audited study reports."""
import json
import pathlib

ROOT=pathlib.Path(__file__).resolve().parents[1]
original=json.loads((ROOT/'analysis/results.json').read_text())
revised=json.loads((ROOT/'refinement/analysis/results.json').read_text())
confirmation=revised['comparisons']['confirmation-batch4']
primary=confirmation['least_queue']
if all(confirmation[p]['ci95_percent'][0]>0 for p in ['least_queue','ready_gate','budget_guard_no_shared']):
    finding='A conditional latency advantage repeated on this laptop for four-image MNIST requests under shared CPU quotas, including the shared-budget ablation.'
elif primary['ci95_percent'][0]>0:
    finding='The four-image latency advantage repeated against shortest queue, but attribution to the proposed mechanism remains incomplete.'
else:
    finding='The four-image discovery did not establish a reliable advantage over shortest queue in the fresh-seed confirmation.'
lines=['# Real-quota MNIST prototype: verdict\n',f'**{finding}**\n',
    'The revised primary single-image comparison did not improve on shortest queue. The four-image condition was a prespecified secondary comparison, followed by a separately recorded fresh-seed confirmation with unchanged code and longer runs. It is a conditional result, not a universal predictive-WASM scheduling speedup.\n',
    '## Fresh-seed confirmation\n\nFive new workload seeds, 30 measured seconds per policy, four genuine digit inferences per request. Values below average each run’s p99; they are not a pooled-request p99. Lower latency is better.\n',
    '| Control | Control p99 | Predictive p99 | Reduction | Nominal paired 95% interval |\n|---|---:|---:|---:|---|']
names={'least_queue':'Shortest queue','ready_gate':'Current kernel readiness','budget_guard_no_shared':'Predictor with separate budget copies'}
for p in names:
    c=confirmation[p];lo,hi=c['ci95_percent']
    lines.append(f"| {names[p]} | {c['baseline_mean']:.2f} ms | {c['candidate_mean']:.2f} ms | {c['improvement_percent']:+.1f}% | [{lo:+.1f}%, {hi:+.1f}%] |")
cpu=revised['cpu_comparisons']['confirmation-batch4']['least_queue']
lines += [f"\nMeasured pipeline CPU: **{cpu['baseline_mean']:.3f} → {cpu['candidate_mean']:.3f} CPU-ms/request** versus shortest queue (**{-cpu['improvement_percent']:+.1f}%**). Extra monitoring/router CPU is counted, not treated as free. These CPU costs are elapsed processor work, not response latency.\n",
    '![Fresh confirmation](refinement/analysis/03-fresh-confirmation.png)\n',
    '## Exact demonstrated setup\n\nFour FIFO Wasmtime replicas on different physical cores of one Ryzen 7 5800H laptop. Each pair shares a real Linux cgroup budget of 50 CPU-ms per 100-ms period; both pairs together have one CPU of worker allowance. Offered load is 75% of capacity estimated from pre-quota CPU calibration, with seeded Poisson arrivals. The coordinator and collector use additional measured CPU. Replica placement and quota allocations stay fixed.\n',
    'The router predicts how pending jobs consume shared remaining CPU time and when the next refill permits execution. It retains routes within 5 ms of the earliest predicted finish, then chooses the shortest queue among them. Current readiness only checks whether a route is presently throttled. The separate-budget ablation duplicates the shared allowance per replica. See [the mechanism explanation](MECHANISM.md).\n',
    '## Boundaries and complete evidence\n\n| Revised matrix condition | Shortest-queue p99 | Predictive p99 | Reduction | Paired 95% interval |\n|---|---:|---:|---:|---|']
for name,label in [('shared-batch1','Shared quotas, one image (primary)'),('shared-batch4','Shared quotas, four images (discovery)'),('independent','Independent quotas, one image'),('unrestricted','No enforced quota')]:
    c=revised['comparisons'][name]['least_queue'];lo,hi=c['ci95_percent']
    lines.append(f"| {label} | {c['baseline_mean']:.2f} ms | {c['candidate_mean']:.2f} ms | {c['improvement_percent']:+.1f}% | [{lo:+.1f}%, {hi:+.1f}%] |")
lines += [f"\nThe original **{original['complete_runs']}**-run study is preserved. The revision and confirmation add **{revised['runs']}** complete runs and **{revised['completed']:,}/{revised['offered']:,}** completed requests. Across both reported studies: **{original['complete_runs']+revised['runs']} runs**, **{original['completed']+revised['completed']:,}/{original['offered']+revised['offered']:,} completed requests**, and **{original['validated_images']+revised['offered_images']:,} image responses**. Development and interrupted runs are retained separately.\n",
    'MNIST remains the real application: the trained 535,818-parameter model has **96.89% test accuracy** on the complete 10,000-image labeled test set. Response parity is checked against the model reference; matching that reference is not 100% classification accuracy. No artificial execution pauses or 3,000-ms failure penalties are used here.\n',
    'Earlier fixed-routing measurements found quota delay-estimation MAE 1.102 ms versus queue-only 1.342 ms. The monitoring on/off study measured +7.52% pipeline CPU, and the separate kernel diagnostic measured 2.26% of one CPU. These are measurements of the unchanged observer from the original study; the new total CPU comparison above is not a new isolated monitoring on/off experiment.\n',
    'Maximum fans remain enabled. Early original runs overlapped another project; resumed auxiliary host diagnostics have a documented gap. Other applications remained active. Fixed affinity is not exclusive core isolation. All comparisons are local to one host/model; five workload seeds and 30-second confirmation runs give limited statistical precision. The bootstrap intervals are nominal and not adjusted for multiple secondary comparisons.\n',
    'This is a working research prototype with a measured scope. Publication novelty is not established merely by a speedup: the narrow shared-ancestor service-forecasting claim must still survive the [closest-method comparison](RELATED-WORK.md). A submission claiming generality needs further hardware/model/load validation and stronger full-system comparisons.\n',
    '- [Complete revised and confirmation report](refinement/analysis/REPORT.md)\n- [Original report, including regressions and monitoring costs](analysis/REPORT.md)\n- [Frozen revised protocol](refinement/PROTOCOL.md) and [prospective confirmation plan](refinement/CONFIRMATION.md)\n- [Machine-readable revised results](refinement/analysis/results.json)\n']
(ROOT/'VERDICT.md').write_text('\n'.join(lines))
print(finding)
