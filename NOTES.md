# NOTES — quick-pika vibration trend classification

Competition: u-quick-pika-95-7579-vibration-trend-classification-8b5c2a08
"Vibration Trend Classification and Onset Estimation" — $20, winner-take-all,
1 paid place, free entry, closes 6 Dec 2026 21:00 WIB (deadline
2026-12-06T14:00:00Z). Program/v1, Python 3.13 stdlib, entrypoint main.py.

## Scoring (from the kit)

- Final phase: 10 hidden cases, 10 points each, 100 total; partial credit
  counts; a prize needs at least one pass. Dev phase: the 8 public
  examples (12–13 points each, 100 total).
- A case passes only if the label matches the reference exactly and, for
  a change, onset_time is within 4 days of the closed interval between
  the adjacent readings bracketing the true onset.
- Final cases: 2 per label (sustained_rise, step_stable, spike_recovery,
  no_change, insufficient_data), covering rules B and C and a spread of
  the temporary effects (floor readings, glitches, restart transients,
  gaps, cycles, heavy-tailed correlated noise).
- Ties on score go to the smaller compressed size of the whole repo,
  then to the earlier receipt. Latest entry counts; max 5 submits/day.
- The entry runs once per case (1.2 s cap, 1 CPU, 1 GB), twice; the two
  runs must write identical bytes. Transcripts of the building sessions
  are required; source must be plain authored Python (no binaries, no
  minified/generated files). No published baseline exists for this pack
  (the kit ships the checker + scorer but no baseline bot).

## Measured results

- Dev pack, graded with the kit's own scorer (program/scorer/main.ts,
  checker mode) on this machine: **score 100, 8/8 cases passed** — the
  maximum. (grade-local itself could not run here: this VM has only
  Python 3.12 and no Docker; the scorer+checker replication is exact,
  and main.py uses no 3.13-only constructs.)
- Onset accuracy on dev changes: dev-1 rise 41.27 vs true 42.09,
  dev-4 step 73.96 vs 74.09, dev-6 step 50.83 vs 50.99, dev-7 spike
  38.71 vs 38.99 — all well inside the ±4-day bracket window.
- Synthetic suite (13 generated cases with known ground truth, kept in
  ../work/synth_test.py): 13/13 — rules A, B and C, late step, ramp
  step, two-stage rise, accelerating rise, slow sustained rise, restart
  transient (no_change), spike with partial recovery, weekly cycle +
  noise (no_change), negligible drift (no_change), and a 30,000-reading
  step classified in 0.26–0.31 s (cap 1.2 s).
- Determinism: two runs over the dev inputs produce byte-identical
  outputs.

## Honest gap assessment

The dev ceiling is reached (100/100). The hidden set is 10 fresh cases
from the same generator families; nothing about the dev set suggests a
saturated ceiling that only size can break — the winning margin will be
label accuracy on the adversarial families (rule C vs a late step, a
transient vs a spike, a small step vs drift). This entry implements the
brief's rules literally, including the confirmation counts, the rule-C
time arithmetic on full active timestamps, and the temporary-effect
handling. A perfect 100 is plausible; 80–90 is the realistic floor if
one or two boundary cases land in the brief's excluded ambiguous zones.
Against ~5,084 entries that is a genuine #1 shot, not a lock: most
entries will miss at least one adversarial family.

## Submit checklist (for the side chat)

- [ ] GitHub repo: create `deelyy78/makefun-vibration-trend` (name used
      in the README badges) and sync these exact files; verify blob SHAs
      match the local commit.
- [ ] Bundle this session's transcripts with the kit CLI (bundle rules:
      --no-discover --no-family etc. as per the standing make.fun flow)
      and run `check` — must pass before submit.
- [ ] Submit from the side chat only, with the bundle; record the
      submission ID + claim code in ~/workspace/makefun/entries-log.md.
- [ ] Entry files: main.py (17,018 B), README.md, NOTES.md, LICENSE —
      all plain text, no binaries. Compressed size is the tie-break;
      do not add files before submitting.
