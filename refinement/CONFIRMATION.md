# Prospective confirmation of the four-image finding

The revised primary single-image comparison did not improve on shortest queue.
The prespecified secondary four-image comparison showed a mean-run p99 reduction
of 15.86% versus shortest queue, 13.13% versus same-feed current readiness, and
16.58% versus the same guarded controller with separate budget copies. These
five-seed, 12-second runs motivate this separate confirmation; they are discovery
evidence and are not relabeled as the primary outcome.

Before collecting any confirmation outcomes, fix the following:

- Keep all source, binaries, quotas, mapping, load, tolerance and model frozen.
- Shared 100-ms quotas; four actual MNIST images/request; original 75% load.
- Five fresh seeds 7301–7305, 30 measured seconds per policy per seed.
- Four controls/policies: shortest queue, current kernel readiness, guarded
  shared-budget forecast, and guarded forecast with separate budget copies.
- Report every run and comparison, including regressions and failures.
- Primary confirmation metric: mean complete-run p99 reduction versus shortest
  queue. Secondary: readiness and the separate-budget ablation; CPU cost,
  deadline misses and generator/dispatch delay.
- Use the existing 20,000 paired-seed bootstrap, nominal 95%; do not interpret
  five seeds or these short runs as independent-machine validation.
- No retuning or extra selective seed replacement based on these outcomes.

Original and revised matrices remain unchanged. This is one declared extension
with new seeds and longer runs, not a replacement for any prior comparison.
