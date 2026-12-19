# Follow-up after the original 206 runs

This is a new version and new experiment, not a replacement for the original
results. The original forecast failed to show a reliable gain against strong
controls. In its no-quota control, router CPU was about 757 microseconds/request
versus 229 for shortest queue, with substantial generator backlog. In the
single-image state-control block, 5,349 of 5,501 completely-idle forecast
decisions went to one worker. Tiny calibration differences were treated as
precise advantages and concentrated traffic.

Changes fixed before new held-out data:

1. Collapse already-queued CPU work within each FIFO lane. Under the original
   constant-rate service model this preserves every predicted completion time;
   2,400 randomized shared/independent/ablated comparisons test that equivalence.
2. The guarded forecast regards predictions within 5 ms of the minimum as tied,
   then selects shortest queue with random ties. Five milliseconds is motivated
   by the observer's existing event coalescing interval, not selected by searching
   held-out outcomes. It is a heuristic tolerance, not a proven error bound.
3. With no enforced quota the guarded method uses shortest queue and detaches
   monitoring. An irrelevant predictor must not create a no-quota regression.
4. All policies avoid computing unused HCL fallback estimates. The recorder
   releases event prefixes after writing them, retaining new arrivals. These
   common harness improvements strengthen the baseline and bound memory growth.

Policies: shortest queue; same-feed current kernel readiness; compact forecast
without tolerance; guarded shared-budget forecast; guarded forecast with shared
budgets duplicated per replica. The last ablation changes budget coupling while
preserving the tolerance and implementation optimizations.

Development seeds 7191–7192, four seconds each, are functional checks only.
Then freeze source and this protocol. New held-out shared-quota cells use seeds
7201–7205, 12 seconds per policy: 100-ms quota periods, one-image and four-image
MNIST requests. Both use the original 75%-nominal-load definition. An independent
100-ms, one-image negative control uses three seeds 7221–7223, eight seconds
per policy. An unrestricted control uses seeds 7231–7233, five seconds, shortest
queue / compact forecast / guarded forecast. Primary comparison remains guarded
forecast versus shortest queue in the shared single-image cell; readiness and
the sharing ablation must also be reported. Preserve every condition and seed.

Model, worker implementation, actual quotas, resource mapping, kernel observer,
classification checks, workload pairing and intended-arrival latency definition
remain the same. Maximum fans are already active. Record host activity; another
project is never stopped or modified. No BPF run-time instrumentation is enabled
during these comparisons. Observer code is unchanged, so its previous kernel
cost diagnostic remains evidence for that implementation, not a fresh cost
measurement of this version. New per-policy total CPU costs are recorded.

Analyze mean run p99 with paired-seed bootstrap intervals, nominal 95%, and
show all per-seed values. Include failures, deadline misses, generator lag,
CPU costs, forecast-exclusion frequency and idle-routing distribution. No
hyperparameter changes after this freeze. A favourable subset does not establish
universal advantage or novelty. Independent hardware is still unavailable.
