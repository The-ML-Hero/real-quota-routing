# Revised real-quota MNIST router

Primary fresh-seed comparison: shortest queue mean run p99 **17.36 ms**, guarded shared-budget forecast **17.46 ms**; reduction **-0.5%**, paired 95% interval **[-35.5%, +21.3%]**.

Completed **179,530/179,530** requests in **94** new held-out runs. **344,098** MNIST images were offered; actual responses covered **10,000** distinct test images with **0** reference disagreements. This is the same trained model and observer as the [original 206-run study](../../analysis/REPORT.md).

The original version did not establish a reliable gain against strong controls. It is retained with all failures, regressions and environment qualifications. This follow-up addresses measured traffic concentration and excessive simulation work. It does not rewrite those results or establish publication novelty.

## Overnight interruption

The user requested a pause after the first shared-quota block completed. Its five complete seed pairs are retained. The incomplete four-image block, observer log, host diagnostics and progress file are archived with `.paused` suffixes. The entire four-image block was restarted with its original seed list and parameters, then the remaining controls ran. Frozen source hashes were verified before resuming. Partial runs are retained as interruption evidence and excluded from the completed-block comparisons; no completed block was chosen according to its outcome.

The auxiliary host-process/fan logger also exited with SIGTERM during the resumed session; its cause is unknown. Its partial log is retained as `host-diagnostics.resume-part1.jsonl`, and the gap/restart are documented in `host-diagnostics-gap.json`. The frozen per-block thermal/frequency monitor and quota-event observer continued. The missing auxiliary samples cannot establish that the host was idle or its fans/temperature constant. The auxiliary logger was restarted during confirmation.

## What changed

Queued work is aggregated per lane without changing the service model’s predictions (2,400 randomized equivalence checks). Predictions within 5 ms of the minimum are treated as tied, with shortest queue and random ties deciding between them. The tolerance is motivated by 5 ms event coalescing; it is not a proven uncertainty bound. All policies avoid unused fallback computations, and the evidence recorder releases prefixes only after writing them. The new compact-only control separates these implementation changes from the tolerance rule. With no enforced quota, the guarded method selects shortest queue and detaches monitoring.

## Every held-out comparison

| Condition | Control | Control p99(ms) | Revised p99(ms) | Reduction(%) | Paired 95% interval(%) |
|---|---|---:|---:|---:|---|
| Shared quotas · 1 image · five seeds | Forecast without tolerance | 39.35 | 17.46 | +55.6 | [+42.9, +65.4] |
| Shared quotas · 1 image · five seeds | Tolerance, separate budgets | 22.48 | 17.46 | +22.3 | [-9.2, +36.1] |
| Shared quotas · 1 image · five seeds | Shortest queue | 17.36 | 17.46 | -0.5 | [-35.5, +21.3] |
| Shared quotas · 1 image · five seeds | Current kernel readiness | 24.90 | 17.46 | +29.9 | [+9.7, +45.8] |
| Shared quotas · 4 images · five seeds | Forecast without tolerance | 110.50 | 95.99 | +13.1 | [-2.1, +22.5] |
| Shared quotas · 4 images · five seeds | Tolerance, separate budgets | 115.07 | 95.99 | +16.6 | [+9.6, +22.1] |
| Shared quotas · 4 images · five seeds | Shortest queue | 114.07 | 95.99 | +15.9 | [+3.8, +24.4] |
| Shared quotas · 4 images · five seeds | Current kernel readiness | 110.49 | 95.99 | +13.1 | [+6.8, +18.1] |
| Independent quotas · 1 image · three seeds | Forecast without tolerance | 57.29 | 35.57 | +37.9 | [+5.1, +55.2] |
| Independent quotas · 1 image · three seeds | Tolerance, separate budgets | 39.96 | 35.57 | +11.0 | [-58.5, +43.6] |
| Independent quotas · 1 image · three seeds | Shortest queue | 38.74 | 35.57 | +8.2 | [-14.1, +36.9] |
| Independent quotas · 1 image · three seeds | Current kernel readiness | 43.21 | 35.57 | +17.7 | [+3.2, +38.3] |
| No CPU quota · three seeds | Forecast without tolerance | 20.59 | 23.17 | -12.5 | [-69.4, +33.8] |
| No CPU quota · three seeds | Shortest queue | 31.77 | 23.17 | +27.1 | [-77.9, +66.6] |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Tolerance, separate budgets | 106.82 | 97.74 | +8.5 | [-1.9, +21.2] |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Shortest queue | 105.80 | 97.74 | +7.6 | [-4.0, +23.6] |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Current kernel readiness | 105.32 | 97.74 | +7.2 | [-8.5, +23.9] |

Positive reduction means lower latency; negative means worse. Five shared-quota seeds and three negative-control seeds offer limited precision. Intervals resample complete paired seeds, not individual requests, and are nominal without multiple-comparison correction.

![All revised conditions](01-revised-all-controls.png)

![Revised paired effects](02-revised-effects.png)

## Completion, deadlines and load-generator delays

| Condition | Policy | Completed/offered | Missed 150ms deadline (%) | Mean run generator p99(ms) | Mean run dispatch p99(ms) |
|---|---|---:|---:|---:|---:|
| Shared quotas · 1 image · five seeds | Shortest queue | 12,612/12,612 | 0.000 | 0.613 | 0.329 |
| Shared quotas · 1 image · five seeds | Current kernel readiness | 12,612/12,612 | 0.000 | 0.790 | 0.448 |
| Shared quotas · 1 image · five seeds | Forecast without tolerance | 12,612/12,612 | 0.024 | 2.535 | 2.043 |
| Shared quotas · 1 image · five seeds | Tolerance, separate budgets | 12,612/12,612 | 0.000 | 1.743 | 1.069 |
| Shared quotas · 1 image · five seeds | Tolerance, shared budget | 12,612/12,612 | 0.000 | 1.477 | 0.806 |
| Shared quotas · 4 images · five seeds | Shortest queue | 3,768/3,768 | 0.478 | 0.835 | 0.400 |
| Shared quotas · 4 images · five seeds | Current kernel readiness | 3,768/3,768 | 0.451 | 0.638 | 0.335 |
| Shared quotas · 4 images · five seeds | Forecast without tolerance | 3,768/3,768 | 0.398 | 1.045 | 0.732 |
| Shared quotas · 4 images · five seeds | Tolerance, separate budgets | 3,768/3,768 | 0.106 | 1.250 | 0.891 |
| Shared quotas · 4 images · five seeds | Tolerance, shared budget | 3,768/3,768 | 0.133 | 1.081 | 0.723 |
| Independent quotas · 1 image · three seeds | Shortest queue | 4,965/4,965 | 0.000 | 1.033 | 0.594 |
| Independent quotas · 1 image · three seeds | Current kernel readiness | 4,965/4,965 | 0.000 | 1.312 | 0.854 |
| Independent quotas · 1 image · three seeds | Forecast without tolerance | 4,965/4,965 | 0.000 | 1.834 | 1.041 |
| Independent quotas · 1 image · three seeds | Tolerance, separate budgets | 4,965/4,965 | 0.000 | 3.125 | 2.367 |
| Independent quotas · 1 image · three seeds | Tolerance, shared budget | 4,965/4,965 | 0.000 | 1.938 | 1.375 |
| No CPU quota · three seeds | Shortest queue | 12,263/12,263 | 0.000 | 9.490 | 8.622 |
| No CPU quota · three seeds | Forecast without tolerance | 12,263/12,263 | 0.000 | 2.755 | 1.163 |
| No CPU quota · three seeds | Tolerance, shared budget | 12,263/12,263 | 0.000 | 3.070 | 1.535 |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Shortest queue | 9,004/9,004 | 0.244 | 0.515 | 0.246 |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Current kernel readiness | 9,004/9,004 | 0.222 | 0.853 | 0.463 |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Tolerance, separate budgets | 9,004/9,004 | 0.189 | 1.147 | 0.776 |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Tolerance, shared budget | 9,004/9,004 | 0.211 | 1.152 | 0.774 |

Latency is measured from intended arrival through the actual response, including dispatch delay. Deadline fractions are request-weighted; generator and dispatch p99 columns average complete-run quantiles. No synthetic failure penalty is inserted.

## CPU cost and mechanism activity

| Condition | CPU control | Control CPU-ms/request | Revised CPU-ms/request | CPU increase(%) |
|---|---|---:|---:|---:|
| Shared quotas · 1 image · five seeds | Shortest queue | 4.378 | 4.748 | +8.5 |
| Shared quotas · 1 image · five seeds | Current kernel readiness | 4.612 | 4.748 | +2.9 |
| Shared quotas · 4 images · five seeds | Shortest queue | 13.837 | 14.257 | +3.0 |
| Shared quotas · 4 images · five seeds | Current kernel readiness | 14.152 | 14.257 | +0.7 |
| Independent quotas · 1 image · three seeds | Shortest queue | 4.426 | 4.967 | +12.2 |
| Independent quotas · 1 image · three seeds | Current kernel readiness | 4.712 | 4.967 | +5.4 |
| No CPU quota · three seeds | Shortest queue | 4.019 | 4.112 | +2.3 |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Shortest queue | 13.703 | 14.405 | +5.1 |
| Fresh confirmation · 4 images · 30 seconds · five seeds | Current kernel readiness | 14.348 | 14.405 | +0.4 |

Pipeline CPU includes workers, coordinator (already including the reader), and collector. Configured inference quotas and coordinator affinity are equal, but CPU actually consumed need not be. The unchanged observer’s earlier separate kernel diagnostic measured 2.26% of one CPU; the earlier full monitoring on/off comparison increased pipeline CPU 7.52%. Those are earlier observer measurements, not a fresh overhead measurement of this revision.

| Condition | Guard excludes any route | Guard excludes a shortest queue | Idle-route counts(replicas0–3) |
|---|---:|---:|---|
| Shared quotas · 1 image · five seeds | 7.64% | 5.26% | {0: 1173, 3: 1168, 2: 1191, 1: 1179} |
| Shared quotas · 4 images · five seeds | 70.67% | 35.85% | {0: 352, 2: 334, 1: 314, 3: 339} |
| Independent quotas · 1 image · three seeds | 30.76% | 14.02% | {1: 386, 3: 376, 2: 398, 0: 402} |
| No CPU quota · three seeds | 0.00% | 0.00% | {1: 64, 0: 57, 2: 56, 3: 51} |
| Fresh confirmation · 4 images · 30 seconds · five seeds | 65.82% | 21.69% | {1: 871, 2: 864, 0: 797, 3: 791} |

Excluding a shortest queue shows that the forecast sometimes changes the queue-only candidate set. This is a recorded decision property, not proof of an unexecuted counterfactual outcome. The same-feed readiness control and separate-budget ablation remain necessary for attributing a gain.

## Scope and evidence

Single Ryzen 7 5800H host, real cgroup-v2 quotas, actual MNIST Wasmtime inference, no artificial execution pauses or latency penalties. Two 50%-CPU parent budgets or four 25%-CPU independent budgets allocate one CPU in total to workers. The unrestricted control removes those caps. Batch four is four real images, not another trained model. Maximum fans were already active; host activity is recorded and the user’s other project is untouched. Other applications, including a browser, were active. Fixed worker affinity does not reserve those cores against other processes or isolate SMT siblings; these are shared-laptop measurements, not an exclusively reserved host.

The earlier fixed-routing prognostic check found quota MAE 1.102 ms versus queue 1.342 ms and RIF-conditioned latency 1.790 ms at 99.62% coverage. Better delay estimates alone did not make the original router faster; this revision must earn any performance claim from the fresh comparisons above.

See [the new frozen protocol](../PROTOCOL.md), `../results/freeze.json`, all per-request/event files and audits, and [machine-readable results](results.json). The original study, closest-method analysis and all negative controls remain in the parent artifact. No second physical machine was available. No claim of universal advantage, first-ever quota-aware routing, or journal acceptance is justified by this prototype alone.

## Fresh-seed confirmation

The four-image benefit was a secondary discovery, not the original primary outcome. Before collecting confirmation outcomes, [a separate plan](../CONFIRMATION.md) fixed five fresh seeds, 30 seconds per policy, and unchanged sources, quotas and tolerance. Its declaration and plan/runner hashes are stored in `../results/confirmation-progress.json`. All 20 confirmation runs are included in the tables above.

Confirmation versus shortest queue: **105.80 to 97.74 ms**, reduction **+7.6% [-4.0%, +23.6%]**. Fresh workload seeds on this same laptop are not independent hardware validation.

![Fresh-seed confirmation](03-fresh-confirmation.png)
