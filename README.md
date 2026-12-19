# Real-quota MNIST routing prototype

> **Repository note (19 December 2026).** This repository was assembled from the surviving copy of the project in
> `edge-wasm-scheduler/research/real-quota-routing`. The source code, analysis scripts, protocols, reports, figures,
> summary results (`analysis/results.json`, `analysis/runs.csv`, `refinement/analysis/results.json`) and observer
> binaries are here and unchanged. **The raw per-run results and the application dependencies are not.** They lived in a
> separate workspace that no longer exists, and this copy only linked to them. `MANIFEST.sha256` still lists every original
> file with its checksum; 1,135 of its 1,238 entries refer to the missing raw data. Analyses that start from raw runs cannot be
> rerun from this repository. Source files are frozen as run, so default paths inside them point to the original machine.

This directory contains the new real Linux CPU-quota implementation and its
experiments. The earlier artificial-pause mechanism study is in a separate
directory and is not evidence for these measurements.

Start with [the combined verdict](VERDICT.md), the
[revised-router report](refinement/analysis/REPORT.md), and the
[original results report](analysis/REPORT.md), then
[what the scheduler changes](MECHANISM.md). The
[frozen protocol](PROTOCOL.md), [closest-method comparison](RELATED-WORK.md),
and [figure guide](analysis/FIGURE-GUIDE.md) explain the scope.

## Application

Four Wasmtime replicas execute the same real, trained MNIST classifier. A
FIFO sidecar validates input, tracks work and serves probes. The router selects
a replica. A read-only eBPF observer records actual quota/runtime events for
the experiment cgroup subtree. The service model accounts for the CPU budget
that siblings consume together. CPU quota allocations remain fixed while
policies are compared.

The model has 535,818 parameters and 96.89% reference test accuracy. See
`results/mnist-test.json`. Batch four means four actual digit inferences per
request, not a second trained model. The same model and Wasmtime binary are
used by every policy in a block.

## Local run

The tested host is an HP OMEN with a Ryzen 7 5800H, 16 logical CPUs, kernel
7.2.11, cgroup v2, a working systemd user manager, and Wasmtime 50.0.1. The
worker/coordinator CPU mapping is explicit in `src/run.py`; this frozen version
assumes logical CPUs 4, 6, 8, 10, 12 and 14 exist. Another host requires a
documented mapping adaptation and new experiment freeze.

Use Python with NumPy (the local experiment environment is
`/tmp/edge-v2-analysis/bin/python`, NumPy 2.5.4). The default application project
is `/home/nerona/edge-wasm-scheduler`; `--project` overrides it.

1. Start the observer in a terminal: `bash src/start-observer.sh` (it starts
   the user slice and requests sudo for the observer). If launching the script
   directly with sudo, first run `systemctl --user start edgequota.slice`.
2. Run a fresh output directory, for example:

```bash
python src/run.py --output results/my-check --layout shared --period-ms 100 \
  --batch 1 --seconds 18 --seeds 8001 8002 8003 8004 8005 \
  --policies least_queue group_work latency hcl_direct prequal budget_no_shared budget \
  --rprobe .5 --rremove .1 --load .75
python src/audit.py results/my-check
```

The worker services are stopped automatically. Writing `quit` to
`results/monitor-mode.txt` stops the observer gracefully. The launcher also
has a 60-minute limit. No synthetic signal is substituted if the observer
cannot load. Do not run two experiment blocks concurrently on this host.

`src/study.py` runs the original fixed matrix and refuses to overwrite
`results/heldout`. Preserve the original results; use a copied artifact and
new output name for a new study. The extra maximum-fan and current-state
comparisons have their own plans and directories. `comparison/src/run.py`
adds only the current-readiness policy; when invoking it, pass `--data`,
`--events`, and `--mode` pointing to this directory’s original `results/`.

## Observer build

The supplied observer was built and successfully loaded on the tested host.
For a new compatible kernel, clang, a C compiler, and libbpf headers/libraries
are needed. Generate BTF declarations for that host before compiling:

```bash
mkdir -p build
cc -O2 src/dump_btf.c -lbpf -o build/dump-btf
build/dump-btf > build/vmlinux.h
clang -g -O2 -target bpf -D__TARGET_ARCH_x86 -Wno-missing-declarations \
  -Wno-pass-failed -Ibuild -c src/observer.bpf.c -o build/observer.bpf.o
cc -O2 -Wall src/observer.c -lbpf -o build/observer
```

This prototype depends on kernel trace/fexit hooks, BTF layout and permission
to load eBPF. Successful compilation alone is not validation; the loader must
report protocol-version-2 readiness and the counter audit must pass.

## Evidence

Every block stores actual quotas, runtime/model/dataset/source hashes,
calibration, per-request timings and classifications, delivered kernel events,
thermal/frequency samples, summaries, audit and cleanup records. Failed
development attempts are retained. `results/heldout/freeze.json` covers the
original source and protocol. `analysis/analyze.py` performs the paired
analysis, raw classification parity and figure generation after all blocks
finish. Generated figures use black/white patterns and distinct line styles.

The separately frozen revision is in `refinement/`. It adds compact simulation,
a fixed 5-ms prediction tolerance, a matching ablation without shared budgets,
and a no-quota fallback to shortest queue. Its code and protocol are covered
by `refinement/results/freeze.json`. An overnight user-requested interruption
is documented in `pause-record.json` and `resume-record.json`; the incomplete
block is retained with a `.paused` suffix and rerun in full. The original
206-run study remains intact.

The user’s separate Flutter/Gradle project overlapped early measurements, and
maximum fans were enabled during the second main block at the user’s request.
See `results/environment-deviation.json`, `results/observer-refresh.json`, and
`results/host-diagnostics.jsonl`. These deviations qualify the results; cooling
is not CPU isolation. Original Kubernetes deployments and earlier results
were not changed by this experiment.
