# Vibration Trend Classification and Onset Estimation

[![make.fun · u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![rank](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/deelyy78/makefun-vibration-trend/rank.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)
[![reward](https://make.fun/badge/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08/deelyy78/makefun-vibration-trend/reward.svg)](https://make.fun/bounty/u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08?utm_source=github&utm_medium=readme&utm_campaign=u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08)

An original classifier for the quick-pika vibration brief, in plain
Python 3.13 (standard library only), for
u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08:
"Classify a vibration series and estimate when its baseline changed."

`main.py` reads each `.in` case (a JSON line with `timestamps` and
`values`) from `MAKEFUN_INPUT_DIR` and writes the matching `.out` JSON
line (`{"label": ..., "onset_time": ...}`) to `MAKEFUN_OUTPUT_DIR`.

## Method

1. **Floor split.** Inactive periods log low floor readings. The sorted
   values are split at their largest gap; the split is trusted only when
   the separation is decisive or the low readings recur interleaved
   through time (a single contiguous low block is a baseline, not a
   floor). The remaining readings are the active ones.
2. **insufficient_data first.** Rule A (fewer than 15 active readings)
   and rule B (active span under 14 days) take precedence over shape.
3. **Glitches.** A reading far from both neighbours while the neighbours
   agree with each other is an isolated glitch: it still counts as an
   active reading and timestamp, but not as shape evidence.
4. **Restart transients.** A short elevated run right after a long
   active gap (or at the series start) that decays steadily back to the
   local baseline is stripped before shape analysis.
5. **Rule C.** A clear upward departure confined to the last 2–5
   non-glitch readings, ending less than 7 days after the midpoint of
   its departure gap, is insufficient_data unless an earlier change is
   confirmed.
6. **Shape, in log space.** A three-segment fit that rises and recovers
   is `spike_recovery`; a single significant level shift that then stays
   flat is `step_stable`; a shift whose post segment keeps climbing, a
   two-stage rise, or a strong sustained climb is `sustained_rise`;
   anything else is `no_change`.
7. **Onset.** The first sustained departure from the pre-change
   baseline: for a step, the walk back from the end at half the step
   size; for a rise, the walk back at a just-above-baseline level,
   cross-checked against a constant-then-line change-point scan; for a
   spike, the start of the elevated run. Reported as the midpoint
   between the last at-baseline reading and the first departed one.

The classifier is deterministic (no clock, no randomness) and runs a
30,000-reading case in well under the 1.2 s per-case cap.
