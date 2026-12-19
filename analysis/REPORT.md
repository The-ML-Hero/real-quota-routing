# Real CPU-quota routing on MNIST — results

The frozen primary comparison does not establish a reliable local latency advantage.

**Environment qualification:** the first main block overlapped the user’s separate Flutter/Gradle project, and a laptop thermal sensor reached 96°C. At the user’s request both fans were changed from automatic to maximum during the second block. The original data are retained, but the first block is not clean controlled evidence and cooling differences must not be credited to routing. Later blocks and the separately declared maximum-fan validation have a different environment. See the environment figure and raw diagnostics.

The shared-budget forecast changed mean run p99 from **603.43 ms to 402.29 ms** versus shortest queue: **+33.3% reduction**, paired seed-bootstrap 95% interval **[-3465.5%, +97.0%]**. Positive percentages mean lower latency; negative percentages mean worse latency. This is the prespecified primary comparison, not the largest observed gain.

Completed **633,524/633,524** offered requests across **206** frozen runs. Each request executed the same trained MNIST model in Wasmtime. There are no artificial pauses and no 3,000-ms failure penalties in these latency figures.

## Conditions and all controls

Four replicas run on different physical cores of one laptop. In shared layout, each pair shares 50 ms of CPU per 100-ms period (12.5 ms per 25-ms period in the shorter-period cell). Independent layout gives each replica 25 ms per 100 ms. Both allocate one CPU in aggregate to workers. These are CPU-time limits, not four independent machines. All policies have identical inference quotas and coordinator affinity. Extra coordinator/collector CPU is measured and is not free.

| Condition | Control | Control mean p99 (ms) | Forecast mean p99 (ms) | Reduction (%) | Paired 95% interval (%) |
|---|---|---:|---:|---:|---|
| Shared quota · 100 ms · 1 image | Shortest queue | 603.43 | 402.29 | +33.3 | [-3465.5, +97.0] |
| Shared quota · 100 ms · 1 image | Shared-quota queue control | 1268.82 | 402.29 | +68.3 | [-12.3, +97.3] |
| Shared quota · 100 ms · 1 image | Recent latency | 407.67 | 402.29 | +1.3 | [-264.2, +93.2] |
| Shared quota · 100 ms · 1 image | Direct-feedback HCL | 995.29 | 402.29 | +59.6 | [-1246.4, +98.1] |
| Shared quota · 100 ms · 1 image | PReQuaL reproduction | 499.21 | 402.29 | +19.4 | [-1289.1, +96.3] |
| Shared quota · 100 ms · 1 image | Forecast: separate budgets | 1961.55 | 402.29 | +79.5 | [+16.4, +98.8] |
| Shared quota · 25 ms · 1 image | Shortest queue | 2824.77 | 2347.16 | +16.9 | [-707.1, +96.3] |
| Shared quota · 25 ms · 1 image | Shared-quota queue control | 3619.15 | 2347.16 | +35.1 | [-337.4, +96.3] |
| Shared quota · 25 ms · 1 image | Recent latency | 6609.86 | 2347.16 | +64.5 | [-20.7, +95.8] |
| Shared quota · 25 ms · 1 image | Direct-feedback HCL | 6320.27 | 2347.16 | +62.9 | [-605.7, +98.3] |
| Shared quota · 25 ms · 1 image | PReQuaL reproduction | 4318.82 | 2347.16 | +45.7 | [-181.8, +97.7] |
| Shared quota · 25 ms · 1 image | Forecast: separate budgets | 4349.00 | 2347.16 | +46.0 | [-1731.7, +97.2] |
| Independent quotas · 100 ms · 1 image | Shortest queue | 49.13 | 82.88 | -68.7 | [-126.6, -28.6] |
| Independent quotas · 100 ms · 1 image | Shared-quota queue control | 51.13 | 82.88 | -62.1 | [-121.6, -9.8] |
| Independent quotas · 100 ms · 1 image | Recent latency | 72.20 | 82.88 | -14.8 | [-53.4, +22.0] |
| Independent quotas · 100 ms · 1 image | Direct-feedback HCL | 106.36 | 82.88 | +22.1 | [+4.5, +42.7] |
| Independent quotas · 100 ms · 1 image | PReQuaL reproduction | 143.50 | 82.88 | +42.2 | [+8.2, +58.7] |
| Independent quotas · 100 ms · 1 image | Forecast: separate budgets | 67.02 | 82.88 | -23.7 | [-74.2, +20.0] |
| Shared quota · 100 ms · 4 images | Shortest queue | 108.23 | 106.59 | +1.5 | [-10.2, +11.0] |
| Shared quota · 100 ms · 4 images | Shared-quota queue control | 116.00 | 106.59 | +8.1 | [+0.0, +18.4] |
| Shared quota · 100 ms · 4 images | Recent latency | 125.56 | 106.59 | +15.1 | [-6.6, +27.4] |
| Shared quota · 100 ms · 4 images | Direct-feedback HCL | 143.34 | 106.59 | +25.6 | [+17.0, +31.9] |
| Shared quota · 100 ms · 4 images | PReQuaL reproduction | 282.64 | 106.59 | +62.3 | [+55.9, +66.5] |
| Shared quota · 100 ms · 4 images | Forecast: separate budgets | 112.96 | 106.59 | +5.6 | [-1.5, +13.4] |

Intervals resample five independent workload seeds, not individual requests. They are nominal intervals with no adjustment for the many secondary comparisons. The control with the best observed mean per cell is descriptive; it is not substituted for the frozen primary control. PReQuaL here is an algorithm reproduction on Python HTTP with four replicas, not a measurement of Google’s production implementation.

![All policies, with patterns and individual seeds](01-all-policy-p99.png)

![Conditional effects](02-conditional-effects.png)

## What the new mechanism contributes

The quota forecast uses delivered kernel runtime/refill events. It predicts how all queued work will consume each shared ancestor’s remaining CPU budget before the next refill. The separate-budget ablation uses the same signals but gives each sibling its own budget copy. Its comparisons above isolate shared accounting more closely than a comparison against default routing does. A positive primary result alone does not establish that this ablation contributes.

| Condition | Quota MAE (ms) | Queue-only MAE (ms) | Recent-latency MAE (ms) |
|---|---:|---:|---:|
| Shared quota · 100 ms · 1 image | 22.382 | 62.455 | 2107.456 |
| Shared quota · 25 ms · 1 image | 49.792 | 102.206 | 2120.680 |
| Independent quotas · 100 ms · 1 image | 3.799 | 3.972 | 5.536 |
| Shared quota · 100 ms · 4 images | 4.408 | 8.685 | 8.624 |

These error measurements compare predictions on the same successfully executed routes under the forecast policy. They do not reveal what latency would have occurred on an unchosen route.

![Prediction error](03-prediction-error.png)

### Prediction with routing held constant

An additional prognostic analysis was defined before the monitoring block ran. It reconstructs outstanding requests and kernel observations delivered before each shortest-queue decision. Quota, queue and latency estimates are compared against the same executed outcome; the quota predictor did not choose these paths. This reduces the concern that good forecast-policy errors merely reflect avoiding difficult requests.

| Predictor | Mean absolute error (ms) | Quota error reduction versus this predictor (%) | Paired 95% interval (%) |
|---|---:|---:|---|
| quota | 1.102 | — | — |
| queue | 1.342 | +17.9 | [+12.8, +21.8] |
| recent_raw | 1.665 | +33.8 | [+29.3, +38.4] |
| recent_times_queue | 1.629 | +32.3 | [+27.8, +37.0] |
| recent_rif_conditioned | 1.790 | +38.4 | [+35.5, +41.5] |

Coverage: 99.62% of shortest-queue monitoring-on requests. Missing initial/stale event state is excluded equally for all estimates and recorded by seed. Pending-work reconstruction must match every stored online queue count exactly. Raw recent latency and RIF-conditioned recent latency are included so a weak multiplication rule is not the only latency comparator.

## Monitoring overhead

With shortest-queue routing held constant, monitoring changed measured pipeline CPU from **4.606 to 4.952 CPU-ms/request**: **+7.5% CPU increase**, paired interval **[+5.9%, +9.7%]**. Pipeline CPU sums worker cgroup CPU, coordinator process CPU (already including the reader), and collector process CPU. The reader must not be added twice.

Collector plus reader consumed an average **5.04% of one CPU** attached, versus **1.39%** detached. This is process overhead, not a complete measurement of BPF execution on unrelated host tasks. The latency and worker CPU on/off comparisons capture additional effects but remain noisy on a shared laptop. Four replicas do not demonstrate monitoring scalability.

Monitoring’s paired p99 reduction was **-47.0% [-119.6, -2.9]**; a negative reduction means a latency increase.

A separate instrumented diagnostic measured the four BPF programs’ kernel execution time over 3 monitored runs. Mean BPF program-body cost was **2.261% of one CPU**, including callbacks on unrelated host tasks that are filtered out of the event stream. Run-time statistics perturb this diagnostic and were enabled only after the main comparisons. This kernel CPU overlaps some worker CPU, so it must not be added again to the pipeline totals. The temporary statistics handle was released: **True**.

![Monitoring costs](04-monitoring-cost.png)

## Longer and unrestricted checks

- unrestricted: shortest-queue mean p99 **17.60 ms**, forecast **563.81 ms**; reduction **-3102.7% [-3735.5, -2546.9]**, 3 paired seeds.
- longer-primary: shortest-queue mean p99 **57.78 ms**, forecast **27.76 ms**; reduction **+52.0% [-4.7, +68.1]**, 2 paired seeds.
- max-fan-primary: shortest-queue mean p99 **48.04 ms**, forecast **52.30 ms**; reduction **-8.9% [-33.7, +6.3]**, 5 paired seeds.

The longer comparison has only two paired seeds; its interval is especially limited. The unrestricted check tests whether the extra machinery is useful without the quota bottleneck.

![Full longer-run timeline](05-longer-run.png)

## Does forecasting add more than current kernel readiness?

In the separate, prospectively declared state-control extension, current-state readiness mean p99 was **36.50 ms**, versus **27.21 ms** for the quota forecast: **+25.4% reduction [-98.9%, +70.8%]**, across five paired seeds.

The readiness control uses the same delivered kernel feed and chooses shortest queue among replicas whose quota ancestors are currently unthrottled on that CPU. If all are throttled it chooses shortest queue. It does not inspect remaining budget or future refill time. This is a same-feed control, not a reproduction of an entire published runtime or a fully optimized readiness-only observer. The separate harness adds this policy while preserving the original forecast implementation. It does not replace the original frozen matrix.

![Current readiness versus forecasting](08-current-state-control.png)

For real four-image batches the same readiness control mean p99 was **175.87 ms**, versus forecast **179.71 ms**: **-2.2% reduction [-16.7%, +11.7%]**, five new paired seeds. This second comparison was declared before its data and began only after kernel run-time instrumentation was released. Both batch sizes are retained.

## Correctness, validity and MNIST

All 11 block audits passed workload parity, timing, count and future-observation checks. Event CPU deltas versus cgroup counters had median absolute discrepancy **0.000%**, maximum **0.095%**, across 170 monitored group/run windows. Windows have slightly different edge timestamps, so this is an accounting consistency check rather than an exact synchronized counter oracle.

![Environment and cooling change](06-environment.png)

The host diagnostic monitor started after the earlier overlapping build was discovered. An absence of Java CPU activity in that later log cannot establish that the earlier block was quiet. Sensor curves show association, not proof that thermal throttling caused any particular latency spike. Maximum fans reduce heat; they do not isolate the benchmark from another project.

The real workload is a trained 784–512–256–10 MNIST MLP, 535,818 parameters, with **96.89% test accuracy on 10,000 labeled images**. Each response is checked against the model reference. Single-image and four-image batches are genuine inference work; the four-image case is not a second independently trained model. MNIST is a practical prototype demonstration, not evidence that the scheduler generalizes to large production models.

The frozen study validated 792,230 image responses across batch requests. Actual responses covered 10,000 distinct test images, with 0 reference-parity disagreements and 0 inconsistent predictions across repeated calls. Unique observed-image accuracy against labels was 96.89%.

![Fixed first 32 MNIST test images](07-mnist-examples.png)

Limits: one physical host, one trained model, short main runs and five seeds, Python transport, dynamic clock/thermal state, approximate quota state with per-CPU residual slices, and conservative charging of the full CPU cost of active requests. Sampled thermal/frequency logs are retained. There is no independent-device validation yet. No guarantee of novelty or publication acceptance follows from these numbers.

## Evidence and reproduction

See [the frozen protocol](../PROTOCOL.md), [all run metrics](runs.csv), [machine-readable analysis](results.json), and `../results/heldout/` for raw per-request outcomes, delivered events, source snapshots, actual quota configurations, thermal logs, audits and cleanup records. `freeze.json` covers experiment source, observer binaries and protocol. The source was not tuned on held-out results. Development and failed technical attempts remain in `../results/`.

From the artifact root, run the observer with `bash src/start-observer.sh`, then use the frozen `src/run.py` commands captured in each metadata file on a compatible cgroup-v2 Linux host. `src/study.py` intentionally refuses to overwrite its original study directory. The model/runtime paths are recorded rather than silently downloaded.
