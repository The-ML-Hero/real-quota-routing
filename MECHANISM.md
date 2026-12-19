# What this scheduler actually changes

It chooses **which already-running Wasmtime replica receives the next MNIST
request**. Replica placement and kernel CPU scheduling are fixed during each
test. It is request dispatch, not a replacement for Linux, Kubernetes, or the
Wasmtime execution engine. Wasmtime does not supply a universal multi-replica
“default router”; this study names the routing controls explicitly. Earlier
Kubernetes placement experiments remain separate evidence.

## What the controls know

- **Shortest queue:** how many of this client’s requests remain outstanding at
  each replica. Random tie breaking prevents fixed preference for one idle CPU.
- **Shared-quota queue control:** also knows which replicas share a parent
  quota; compares aggregate pending CPU work between parents.
- **Recent latency / HCL:** also learns from actual previous responses. HCL
  conditions recent latency on similar request counts. The PReQuaL reproduction
  obtains server-side information through asynchronous probes.
- **Quota forecast:** additionally receives actual runtime and period/refill
  events from the kernel. It estimates when each candidate request would finish,
  given queued work and future exhaustion/refill of its ancestors’ CPU budgets.
  It then selects the smallest predicted finish time.

The forecast is a service model, not a neural network or the earlier linear
CPU-utilization extrapolator. CPU cost is calibrated on genuine MNIST inference.
No future scripted workload or artificial run/pause schedule is provided.

## Revised routing rule

The separately frozen revision first finds the earliest predicted finish,
then keeps all destinations within 5 ms of that prediction. It chooses the
shortest queue in this set, with random ties. This limits sensitivity to tiny
calibration differences; 5 ms is a fixed heuristic motivated by the observer's
coalescing interval, not a proven error bound. Its compact service simulation
aggregates FIFO work without changing the model's predicted finish times.

The **current kernel readiness** control uses the same delivered events, but
only asks whether a destination's quota ancestors are currently throttled.
It chooses the shortest queue among currently ready replicas, falling back
to all replicas if none is ready. It does not predict whether executing the
new request and pending sibling work would exhaust a budget before completion.
The separate-budget ablation keeps the revised rule but duplicates each
shared parent's budget per replica. These controls distinguish forecasting
from merely reading kernel status and distinguish sharing from independent
per-replica estimates. Without enforced quotas, the revised router uses
shortest queue with monitoring detached.

## Why sharing matters

Consider a small illustrative example (not an experiment result). It is 90 ms
into a quota period, and the next refill is at 100 ms. Two replicas share parent
A; two others share parent B. A has 4 CPU-ms remaining, B has 10 CPU-ms. Each
parent already has one 3-CPU-ms job outstanding on one of its two replicas.

For a new 3-CPU-ms job, both unused replicas have an empty queue. If the new job
goes to A, its two jobs can execute together for 2 ms, exhausting their **shared
4 CPU-ms**. Both then wait until the refill and finish at about 101 ms. If it
goes to B, both jobs can finish at about 93 ms because B has enough shared CPU
time. Copying A’s 4-ms budget independently to both replicas incorrectly
predicts that they could both finish at 93 ms.

The joint simulation debits the parent once for the sum of its descendants’
execution. It also reserves pending dispatches before the next routing decision,
so a new request cannot repeatedly consume the same predicted available service.
The ablation deliberately duplicates the shared budget while retaining the same
telemetry. Queue-only controls are included because topology knowledge alone
could explain part of a gain.

## When an advantage is plausible

An alternative route must actually have earlier usable service: more remaining
quota, an earlier refill, or less competing work under its ancestors. The model
must be accurate and arrive cheaply enough to act before the state changes.
When all routes are equally unavailable, prediction cannot create CPU time.
Short periods, low demand, independent budgets, stale observations, cheap jobs,
or expensive monitoring may remove the advantage. The full results must retain
those boundaries.

The prototype estimates remaining service; it does not promise a deadline.
Linux quotas are ceilings, not CPU reservations. Per-CPU residual slices,
accounting races and coalesced events introduce uncertainty. Active requests
are conservatively charged their full calibrated CPU cost. Missing/stale phase
information falls back to observed-feedback routing and is counted.

## What the measured latency includes

The generator schedules seeded Poisson arrivals. End-to-end latency starts at
the intended arrival, including router delay and any waiting for the 128-thread
HTTP client pool. Jobs are queued rather than rejected when that pool is busy.
The report separately records dispatch lag, HTTP-start lag, server queue/service
time, failures and deadline misses. A large gain caused by reducing backlog is
different from making one model invocation intrinsically faster. No 3-second
failure penalty is substituted into the p95/p99 here.

All policies have the same worker quotas, coordinator affinity, client limit,
images and trained model within a comparison block. They need not consume the
same total CPU: monitoring and extra probes are real costs, explicitly measured.
Four pinned worker cores on one laptop are not four edge devices. Maximum fans
and another project’s builds affect the host environment and are documented.
