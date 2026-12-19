# Actual CPU-quota study — frozen before held-out runs

This study evaluates a prototype, not an established publication result. All
replicas run on one AMD Ryzen 7 5800H host. Logical quota groups are not separate
machines. No SIGSTOP/SIGCONT, scripted execution windows, or future quota
calendar is supplied to the router.

## Application and resources

Every policy runs the identical trained MNIST MLP in Wasmtime, including the
same FIFO sidecar. Requests contain one image or four distinct images. Results
are checked against the model's reference predictions; model accuracy against
10,000 test labels is separately 96.89%. An incorrect model classification is
not a transport failure. The model and dataset hashes are recorded per block.

Four workers use separate physical cores (logical CPUs 4, 6, 8, 10). Shared
layout: two sibling workers share each of two 50%-CPU parent quotas.
Independent layout: four workers each receive a 25%-CPU quota. Both allocate
one CPU in total to inference and worker-side RPC/monitoring work. All routers
use the same coordinator affinity (12, 14). Coordinator and collector CPU are
reported in addition to worker CPU; identical inference quotas do not imply
identical total CPU consumed. The root collector is outside inference quotas.

## Mechanism and controls

`budget` observes actual kernel refill/throttle events and task runtime. A
joint service simulation debits each shared ancestor once for work executed
by every active descendant. Pending dispatches are reserved before submitting
HTTP work. It predicts earliest completion on four possible routes.
`budget_no_shared` uses the same events but incorrectly gives each sibling an
independent copy of its ancestor's remaining quota. This tests the contribution
of accounting for shared budgets, rather than telemetry alone.

Controls: shortest queue with random tie breaking; topology-aware aggregate
queued work; recent-latency-times-outstanding-work; direct-feedback hot/cold
latency selection; and an algorithm reproduction of PReQuaL. The latter uses
asynchronous probes, a reuse/age-limited pool, RIF-conditioned server latency,
and hot/cold selection. It is not Google's RPC implementation. For four
servers the pool has two entries; development testing compared 0.5, 1, and 3
probes/request with corresponding removal rates 0.1, 0.25, and 1. The lowest
probe rate had the best development mean p99, so 0.5/0.1 is frozen for held-out
runs. The default three-probe reproduction overloaded this Python HTTP
transport; these failures are retained, not used as the principal claim.

## Matrix and analysis

Development seeds: 7095–7099. Held-out seeds: 7101–7105. Each policy receives
the same seeded Poisson arrivals and image indices within a block. Policy
order is shuffled per seed. Equal post-quota warmup precedes each run.
Main runs last 18 seconds per policy in four cells:

1. Shared quotas, 100-ms periods, one image/request (primary).
2. Shared quotas, 25-ms periods, one image/request.
3. Independent quotas, 100-ms periods, one image/request.
4. Shared quotas, 100-ms periods, four images/request.

Nominal load is 75% of calibrated aggregate CPU capacity, computed before
enforcement and held constant for all policies in a block. Probe CPU is real
additional work paid within the same worker quotas. An unrestricted control,
paired monitoring-on/off runs, and longer 45-second primary-condition runs
follow. These extensions are separate from the main matrix.

Primary outcome: per-run end-to-end p99 from intended arrival, compared with
shortest queue (selected as primary strong control using development data).
All other controls, cells, ablations, failures, and generator delays remain
visible. Paired bootstrap confidence intervals resample seeds, never treat
individual requests as independent replications. Five seeds provide limited
precision. Report per-cell effects and all strong controls; do not replace
the primary comparison with whichever comparison gives the largest effect.
Failures and 150-ms deadline misses are reported separately; no invented
3,000-ms latency penalty is inserted.

Counter accuracy compares event-based CPU deltas with actual `cpu.stat`.
Predictor MAE compares quota estimates, queue-only estimates, and recent
latency on the same dispatched paths. This is prognostic validation, not
unobserved counterfactual route latency. Monitoring cost includes collector
and reader process CPU plus paired application latency/CPU changes. Kernel
instrumentation running on unrelated host tasks is not isolated by those
process counters. No low-overhead claim follows from collector CPU alone.

## Limits and integrity

CPU quotas are upper bounds, not reserved service. Residual per-CPU slices,
concurrent accounting, and 5-ms event coalescing make remaining budget an
estimate. Pending active jobs are conservatively charged their full calibrated
CPU cost. The router sees only observations delivered before its decision;
missing/stale phase uses direct-feedback routing, with fallback rate reported.
Audit workload parity, future-event exclusion, actual throttling, and source
hashes. Thermal and sampled frequency logs are retained. Do not tune source
or parameters after seeing held-out outcomes. Interruptions/failures remain
in the artifact; any rerun needs an explicit technical reason.

Passing these local tests would support a conditional prototype claim. It
would not establish novelty, independent-hardware generalization, or journal
acceptance. Closest primary baseline: [PReQuaL, NSDI 2024](https://www.usenix.org/system/files/nsdi24-wydrowski.pdf).
Kernel semantics: [CFS bandwidth control](https://docs.kernel.org/scheduler/sched-bwc.html).
