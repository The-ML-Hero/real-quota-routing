# Real-quota MNIST prototype: verdict

**The four-image discovery did not establish a reliable advantage over shortest queue in the fresh-seed confirmation.**

The revised primary single-image comparison did not improve on shortest queue. The four-image condition was a prespecified secondary comparison, followed by a separately recorded fresh-seed confirmation with unchanged code and longer runs. It is a conditional result, not a universal predictive-WASM scheduling speedup.

## Fresh-seed confirmation

Five new workload seeds, 30 measured seconds per policy, four genuine digit inferences per request. Values below average each run’s p99; they are not a pooled-request p99. Lower latency is better.

| Control | Control p99 | Predictive p99 | Reduction | Nominal paired 95% interval |
|---|---:|---:|---:|---|
| Shortest queue | 105.80 ms | 97.74 ms | +7.6% | [-4.0%, +23.6%] |
| Current kernel readiness | 105.32 ms | 97.74 ms | +7.2% | [-8.5%, +23.9%] |
| Predictor with separate budget copies | 106.82 ms | 97.74 ms | +8.5% | [-1.9%, +21.2%] |

Measured pipeline CPU: **13.703 → 14.405 CPU-ms/request** versus shortest queue (**+5.1%**). Extra monitoring/router CPU is counted, not treated as free. These CPU costs are elapsed processor work, not response latency.

![Fresh confirmation](refinement/analysis/03-fresh-confirmation.png)

## Exact demonstrated setup

Four FIFO Wasmtime replicas on different physical cores of one Ryzen 7 5800H laptop. Each pair shares a real Linux cgroup budget of 50 CPU-ms per 100-ms period; both pairs together have one CPU of worker allowance. Offered load is 75% of capacity estimated from pre-quota CPU calibration, with seeded Poisson arrivals. The coordinator and collector use additional measured CPU. Replica placement and quota allocations stay fixed.

The router predicts how pending jobs consume shared remaining CPU time and when the next refill permits execution. It retains routes within 5 ms of the earliest predicted finish, then chooses the shortest queue among them. Current readiness only checks whether a route is presently throttled. The separate-budget ablation duplicates the shared allowance per replica. See [the mechanism explanation](MECHANISM.md).

## Boundaries and complete evidence

| Revised matrix condition | Shortest-queue p99 | Predictive p99 | Reduction | Paired 95% interval |
|---|---:|---:|---:|---|
| Shared quotas, one image (primary) | 17.36 ms | 17.46 ms | -0.5% | [-35.5%, +21.3%] |
| Shared quotas, four images (discovery) | 114.07 ms | 95.99 ms | +15.9% | [+3.8%, +24.4%] |
| Independent quotas, one image | 38.74 ms | 35.57 ms | +8.2% | [-14.1%, +36.9%] |
| No enforced quota | 31.77 ms | 23.17 ms | +27.1% | [-77.9%, +66.6%] |

The original **206**-run study is preserved. The revision and confirmation add **94** complete runs and **179,530/179,530** completed requests. Across both reported studies: **300 runs**, **813,054/813,054 completed requests**, and **1,136,328 image responses**. Development and interrupted runs are retained separately.

MNIST remains the real application: the trained 535,818-parameter model has **96.89% test accuracy** on the complete 10,000-image labeled test set. Response parity is checked against the model reference; matching that reference is not 100% classification accuracy. No artificial execution pauses or 3,000-ms failure penalties are used here.

Earlier fixed-routing measurements found quota delay-estimation MAE 1.102 ms versus queue-only 1.342 ms. The monitoring on/off study measured +7.52% pipeline CPU, and the separate kernel diagnostic measured 2.26% of one CPU. These are measurements of the unchanged observer from the original study; the new total CPU comparison above is not a new isolated monitoring on/off experiment.

Maximum fans remain enabled. Early original runs overlapped another project; resumed auxiliary host diagnostics have a documented gap. Other applications remained active. Fixed affinity is not exclusive core isolation. All comparisons are local to one host/model; five workload seeds and 30-second confirmation runs give limited statistical precision. The bootstrap intervals are nominal and not adjusted for multiple secondary comparisons.

This is a working research prototype with a measured scope. Publication novelty is not established merely by a speedup: the narrow shared-ancestor service-forecasting claim must still survive the [closest-method comparison](RELATED-WORK.md). A submission claiming generality needs further hardware/model/load validation and stronger full-system comparisons.

- [Complete revised and confirmation report](refinement/analysis/REPORT.md)
- [Original report, including regressions and monitoring costs](analysis/REPORT.md)
- [Frozen revised protocol](refinement/PROTOCOL.md) and [prospective confirmation plan](refinement/CONFIRMATION.md)
- [Machine-readable revised results](refinement/analysis/results.json)
