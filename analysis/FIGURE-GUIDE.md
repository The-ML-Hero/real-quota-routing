# Reading the figures

1. **All-policy p99:** every bar represents the average of five run p99 values.
   Each dot is one complete run, not one request. Lower is better. The vertical
   axis is logarithmic: equal spacing represents multiplication, not equal
   added milliseconds. Patterns and labels distinguish policies without color.
2. **Conditional effects:** the point is p99 reduction versus shortest queue;
   the line is a paired-seed 95% bootstrap interval. Right of zero means the
   forecast helped; left means it worsened latency. An interval crossing zero
   does not resolve the direction reliably with these five seeds.
3. **Prediction error:** a smaller bar means predictions were closer to the
   measured delay on the same executed requests. The selected-route comparison
   alone can be affected by the forecast’s routing choices; read the separate
   fixed-shortest-queue prognostic table too. The vertical axis is logarithmic
   so errors from different conditions remain visible.
4. **Monitoring cost:** routing stays shortest queue in both cases. The stacked
   bars show CPU time actually consumed per offered request; the dots show
   each run’s p99. Reader CPU is already inside the coordinator segment.
5. **Longer run:** dashed circles are shortest queue; solid squares are the
   forecast. The upper plot shows each second’s p99, the lower successful
   completions per second. The whole fixed first longer-run seed is shown.
6. **Environment:** sensor temperature, sampled CPU clock, fan RPM, and later
   Java activity explain which environmental changes were observed. The dotted
   vertical line marks when maximum fans were verified. Blank earlier fan/Java
   records mean missing measurements, not zero load.
7. **MNIST:** the fixed first 32 test images and predictions from actual WASM
   responses. Label is ground truth; WASM is the model output. Any mismatch is
   explicitly marked. This figure is not a selected accuracy sample.
8. **Current-state control:** compares shortest queue, shortest queue restricted
   by current kernel readiness, and the future-service forecast. Bars are five
   run means; dots are individual seeds. This is a separately declared extension.

P99 of 40 ms means approximately 99% of measured successful requests finished
within 40 ms in that run. The clock begins at intended arrival and includes
client/router backlog. Failure counts are reported separately; no invented
failure penalty is inserted into these plots. CPU-ms/request means CPU time
consumed, not elapsed response time. The report flags the early block’s external
build and the mid-study cooling change.
