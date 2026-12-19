# Closest mechanisms and the defensible contribution

This is a targeted update to the earlier literature review, checked on
4 November 2026. Search terms included CPU quota routing, shared cgroup budget
dispatch, remaining-budget load balancing, and quota replenishment routing.
Failure to find an exact duplicate is not proof that none exists.

| Primary source | Already established | What this prototype tests differently |
|---|---|---|
| [PReQuaL, NSDI 2024](https://www.usenix.org/system/files/nsdi24-wydrowski.pdf) | Request routing using asynchronous probes, in-flight requests, latency, hot/cold selection, and accounting for the router’s own new requests in cached probe state. | Predict the remaining execution service of fixed Linux quota ancestors, including consumption by sibling replicas. Merely incrementing a pending-work ledger is not a new contribution. |
| [Autothrottle, NSDI 2024](https://www.usenix.org/conference/nsdi24/presentation/wang-zibo) | CPU throttling as a useful control signal; application/per-service controllers change CPU allocation to meet latency targets. | Keep quota allocations fixed and choose a destination for each request using within-period budget estimates. “Using throttling for scheduling” is too broad a novelty claim. |
| [Getting to the Bottom of Serverless Billing, 2025 preprint](https://arxiv.org/html/2506.01283v1) | Quantized CPU service under quota/period enforcement and its effect on serverless execution time and billing. | Online dispatch under shared quota ancestry, not discovering quantization or deriving the basic quota waiting-time equation. |
| [Reducing Tail Latencies Through Environment- and Neighbour-aware Thread Management, 2024 preprint](https://arxiv.org/html/2407.11582v1) | Quota-related overcommitment, neighbours’ CPU usage, and adapting thread pools to reduce tail latency. | Route between FIFO replicas with fixed concurrency and quotas; do not attribute a win to allowing one method a different worker thread count. |
| [Mitigating Unnecessary Throttling in Linux CFS Bandwidth Control, SBAC-PAD 2022](https://rakeshk.folk.ntnu.no/pubs/SBACPAD22.pdf) | Accounting effects that create unnecessary throttling; kernel mechanisms to improve accounting and bandwidth-control overhead. | Observe an unchanged quota controller and adapt application-level dispatch. Do not claim to fix or replace the kernel accounting algorithm. |
| [Serverless platform driven CPU loadbalancing, 2026 preprint](https://arxiv.org/html/2608.05633v1) | Control-plane knowledge steers scheduling domains through a custom SchedExt scheduler and virtual-time prioritization. | Read scheduler events without replacing the CPU scheduler, then route requests according to hierarchical budget depletion/refill estimates. eBPF-assisted serverless scheduling itself is already explored. |
| [SledgeScale, SEC 2025](https://faculty.cs.gwu.edu/timwood/papers/25-SEC-sledgescale.pdf) | A complete Wasm platform with load-aware dispatch, EDF priorities, preemption, and a high-performance networking/runtime design. | Predict service under fixed kernel quota ancestors rather than replace its entire runtime. With homogeneous requests and equal relative deadlines, priority-specific features are not fully exercised here. We have not benchmarked the full SledgeScale platform and cannot claim to outperform it. |
| [Request Scheduling Under Multi-Tenant Resource Contention Using Programmable Switches, PN 2025 workshop](https://www.zuqingzhu.info/pub_doc/2025/Conext_2025.pdf) | Server-generated admission tokens, request buffering, and load monitoring using queue, completion, latency and CPU measurements. | Forecast quota exhaustion/refill and sibling consumption, rather than equate current capacity tokens with future executable service. The same-feed kernel-readiness extension is an additional control, not a reproduction of this switch/RDMA architecture. |

## Narrow hypothesis worth testing

Under fixed hierarchical CPU quotas, independent replica delay estimates can
mistake a shared remaining CPU allowance for several independent allowances.
A joint forecast of the service consumed by pending dispatches may reduce tail
latency relative to queue/latency feedback and to a quota-aware estimator that
duplicates shared budgets.

This is a candidate systems contribution: the combination of online
observability, shared-ancestor service forecasting, practical dispatch, and a
measured causal ablation. The ingredients individually are established. A
generic token bucket, forecast, virtual queue, or hierarchy-aware debit is not
claimed as an invention.

## Evidence needed for a paper claim

1. A repeatable real-quota advantage against the strongest relevant controls,
   with identical inference budgets, complete outcomes and total measured CPU.
2. A shared-budget ablation that changes the outcome; otherwise the claimed
   coupling mechanism has not earned credit for the improvement.
3. A predictor accuracy check that is not explained solely by selecting easier
   routes, plus observable-state accuracy and monitoring-on/off costs.
4. Boundaries: shorter periods, independent quotas and no quota should be
   retained even if they remove the benefit.
5. Further validation on another host/model and longer runs before claiming
   generality. The available machine and MNIST establish a prototype scope.

The current study addresses the local empirical part. Publication novelty
requires comparing the final precise claim with full closest-method designs
and code, ideally with the professor’s review. Calling the project “the first
predictive WASM scheduler” or “the first quota-aware router” is unsupported.
WASM is the demonstrated runtime, not by itself the algorithmic novelty.
