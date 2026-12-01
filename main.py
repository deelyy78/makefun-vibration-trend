"""Vibration trend classification and onset estimation.

Reads one JSON case ({"timestamps": [...], "values": [...]}) per .in file in
MAKEFUN_INPUT_DIR and writes {"label": ..., "onset_time": ...} to the matching
.out file in MAKEFUN_OUTPUT_DIR. Python 3.13, standard library only.

Method, following the brief:
  1. Split off the low inactive "floor" readings (a tight low cluster parted
     from the active readings by the largest value gap in the lower range).
     The rest are the active readings.
  2. insufficient_data rules A (fewer than 15 active readings) and B (active
     span under 14 days) take precedence over shape.
  3. Mark isolated glitches (a reading far from both of its neighbours while
     the neighbours agree with each other); glitches still count as active
     readings and timestamps, but not as shape evidence.
  4. Rule C: a clear upward departure confined to the last 2-5 non-glitch
     readings, ending less than 7 days after the midpoint of its departure
     gap, is insufficient_data unless an earlier change is confirmed.
  5. Otherwise classify the shape of the de-glitched active series in log
     space: a three-segment fit that rises and recovers is a spike; a single
     significant level shift that then stays flat is a step; a shift whose
     post segment keeps climbing (or that comes in two stages, or a strong
     sustained linear climb) is a sustained rise; anything else is no_change.
  Onset is the first sustained departure from the pre-change baseline,
  reported as the midpoint between the last at-baseline reading and the
  first departed one.
"""

import json
import math
import os
from statistics import median

CHANGE_LABELS = ("sustained_rise", "step_stable", "spike_recovery")


def split_floor(times, values):
    """Active readings: drop the low floor cluster, if one is clearly split.

    The split is the largest value gap in the sorted readings. It is only
    trusted when the separation is decisive (a gap of 2.6x or more, or the
    low cluster topping out under 30% of the upper median) or when the low
    readings are interspersed through time, recurring between active ones:
    a single contiguous low block is a baseline, not a floor, however far
    below a later level it sits.
    """
    n = len(values)
    if n < 8:
        return list(zip(times, values))
    sv = sorted(values)
    best_ratio, best_k = 1.0, -1
    for k in range(1, n - 4):
        if sv[k - 1] > 0:
            ratio = sv[k] / sv[k - 1]
            if ratio > best_ratio:
                best_ratio, best_k = ratio, k
    if best_k <= 0 or best_ratio < 1.4:
        return list(zip(times, values))
    floor_max = sv[best_k - 1]
    upper_median = median(sv[best_k:])
    accept = best_ratio >= 2.6 or floor_max <= 0.30 * upper_median
    if not accept and floor_max <= 0.55 * upper_median:
        labels = [v > floor_max for v in values]
        switches = sum(1 for i in range(1, n) if labels[i] != labels[i - 1])
        accept = switches >= 4
    if not accept:
        return list(zip(times, values))
    return [(t, v) for t, v in zip(times, values) if v > floor_max]


def glitch_flags(values):
    """True for isolated one-reading excursions (neighbours agree, it does not)."""
    m = len(values)
    flags = [False] * m
    for i in range(m):
        left = values[max(0, i - 2):i]
        right = values[i + 1:i + 3]
        lm = median(left) if left else None
        rm = median(right) if right else None
        v = values[i]
        if lm and rm:
            if abs(math.log(lm / rm)) <= math.log(1.7):
                ref = math.sqrt(lm * rm)
                if v > 2.3 * ref or v < ref / 2.3:
                    flags[i] = True
        elif lm or rm:
            ref = lm if lm else rm
            if v > 3.0 * ref or v < ref / 3.0:
                flags[i] = True
    return flags


def med3(ys):
    """Median-of-3 smoothing of a log series (glitch and noise suppression)."""
    m = len(ys)
    out = []
    for i in range(m):
        lo = max(0, i - 1)
        hi = min(m, i + 2)
        out.append(median(ys[lo:hi]))
    return out


def med5(ys):
    """Median-of-5 smoothing, used to walk a departure run back to its start."""
    m = len(ys)
    out = []
    for i in range(m):
        lo = max(0, i - 2)
        hi = min(m, i + 3)
        out.append(median(ys[lo:hi]))
    return out


def departure_onset(times, smooth, level, anchor):
    """Start of the run above `level` containing `anchor`.

    Walks left from the anchor while the smoothed series stays above the
    level, bridging a single dipped reading; the onset is the midpoint
    between the run's first reading and the one before it.
    """
    n = len(times)
    a = anchor
    if smooth[a] <= level:
        for k in range(a, min(n, a + 4)):
            if smooth[k] > level:
                a = k
                break
    start = a
    dips = 0
    i = a - 1
    while i >= 0:
        if smooth[i] > level:
            start = i
            i -= 1
        elif dips < 1 and i - 1 >= 0 and smooth[i - 1] > level:
            dips += 1
            i -= 1
        else:
            break
    if start == 0:
        return times[0]
    return 0.5 * (times[start - 1] + times[start])


def noise_sigma(ys):
    """Robust log-noise scale from successive differences."""
    if len(ys) < 3:
        return 0.05
    diffs = [abs(ys[i + 1] - ys[i]) for i in range(len(ys) - 1)]
    return max(0.015, median(diffs) / 0.6745 / math.sqrt(2.0))


class Series:
    """The series a shape test runs on: times plus log values, prefix sums."""

    def __init__(self, times, logs):
        self.t = times
        self.y = logs
        self.n = len(logs)
        self.p1 = [0.0]
        self.p2 = [0.0]
        for v in logs:
            self.p1.append(self.p1[-1] + v)
            self.p2.append(self.p2[-1] + v * v)

    def sse(self, a, b):
        """Sum of squared errors of a constant fit over y[a:b]."""
        if b - a < 1:
            return 0.0
        s = self.p1[b] - self.p1[a]
        return (self.p2[b] - self.p2[a]) - s * s / (b - a)

    def mean(self, a, b):
        return (self.p1[b] - self.p1[a]) / (b - a)

    def best_split(self, lo=4, hi=None):
        """Split index minimising two-segment constant SSE, and that SSE."""
        if hi is None:
            hi = self.n - 4
        best_j, best_sse = -1, None
        for j in range(max(lo, 1), min(hi, self.n - 1) + 1):
            s = self.sse(0, j) + self.sse(j, self.n)
            if best_sse is None or s < best_sse:
                best_j, best_sse = j, s
        return best_j, best_sse

    def linear_sse(self, a=0, b=None):
        """SSE of a least-squares line fit of y[a:b] against time."""
        if b is None:
            b = self.n
        m = b - a
        if m < 3:
            return self.sse(a, b)
        xs = self.t[a:b]
        ys = self.y[a:b]
        mx = sum(xs) / m
        my = sum(ys) / m
        sxx = sum((x - mx) ** 2 for x in xs)
        if sxx <= 0:
            return self.sse(a, b)
        sxy = sum((x - mx) * (v - my) for x, v in zip(xs, ys))
        slope = sxy / sxx
        return sum((v - (my + slope * (x - mx))) ** 2 for x, v in zip(xs, ys)), slope, my, mx


def rise_onset(s, times, smooth, base, sigma):
    """Onset of a sustained rise.

    The walk-back onset (first reading of the elevated run) lags a slow
    rise, so it is checked against a constant-then-line change-point scan:
    when the scan's departure point is close to the walk's, the scan's is
    sharper; when they disagree wildly, the scan was fooled by baseline
    structure and the walk stands.
    """
    walk = departure_onset(times, smooth, base + max(1.3 * sigma, 0.04), s.n - 1)
    best = None
    for j in range(5, s.n - 4):
        lin = s.linear_sse(j, s.n)
        if isinstance(lin, tuple):
            tot = s.sse(0, j) + lin[0]
            if best is None or tot < best[0]:
                best = (tot, j)
    if best is not None:
        j = best[1]
        cand = 0.5 * (times[j - 1] + times[j])
        if walk - 6 <= cand <= walk:
            return cand
    return walk


def detect_change(times, logs, sigma):
    """Classify a confirmed change on a (possibly binned) log series.

    Returns (label, onset_time) or None when nothing significant is found.
    """
    s = Series(times, logs)
    n = s.n
    if n < 10:
        return None
    smooth = med5(logs)
    sse0 = s.sse(0, n)
    if sse0 <= 0:
        return None
    d_thr = max(0.13, 2.5 * sigma)

    # Spike: best three-segment fit whose middle rises and then recovers.
    # A confirmable spike needs a real pre-onset baseline (at least 6 readings
    # spanning 10 days), a multi-day middle, and readings after the recovery.
    best = None
    for j1 in range(4, n - 6):
        if j1 < 6 or times[j1 - 1] - times[0] < 10:
            continue
        for j2 in range(j1 + 3, n - 3):
            if times[j2 - 1] - times[j1] < 2:
                continue
            a = s.mean(0, j1)
            b = s.mean(j1, j2)
            c = s.mean(j2, n)
            up = b - max(a, c)
            if up < max(0.17, 2.5 * sigma):
                continue
            if b - a <= 0 or (b - c) / (b - a) < 0.45:
                continue
            if c - a > 0.4 * (b - a):
                continue
            sse3 = s.sse(0, j1) + s.sse(j1, j2) + s.sse(j2, n)
            if best is None or sse3 < best[0]:
                best = (sse3, j1, j2, a, b)
    if best is not None and best[0] <= 0.85 * sse0:
        _, j1, _, base, mid = best
        level = base + 0.4 * (mid - base)
        onset = departure_onset(times, smooth, level, j1)
        return ("spike_recovery", onset)

    # Step / rise: best two-segment constant fit.
    j, sse_s = s.best_split()
    if j > 0:
        m1 = median(logs[:j])
        m2 = median(logs[j:])
        delta = m2 - m1
        if delta >= d_thr and sse_s <= 0.75 * sse0:
            sub_thr = max(0.2, 3.0 * sigma)
            # Does the post segment keep climbing (slope or a second step)?
            post = Series(times[j:], logs[j:])
            keeps_rising = False
            if post.n >= 8:
                lin = post.linear_sse()
                if isinstance(lin, tuple):
                    sse_l, slope, my, mx = lin
                    span = times[-1] - times[j]
                    if slope > 0 and math.exp(slope * span) >= 1.6 and sse_l <= 0.7 * post.sse(0, post.n):
                        keeps_rising = True
                pj, psse = post.best_split(lo=5, hi=post.n - 5)
                if pj > 0 and psse <= 0.6 * post.sse(0, post.n):
                    if median(post.y[pj:]) - median(post.y[:pj]) >= sub_thr:
                        keeps_rising = True
            # Or did the pre segment already step up once (two-stage rise)?
            pre = Series(times[:j], logs[:j])
            walk_base = m1
            if pre.n >= 12 and not keeps_rising:
                pj, psse = pre.best_split(lo=5, hi=pre.n - 5)
                if pj > 0 and psse <= 0.6 * pre.sse(0, pre.n):
                    if median(pre.y[pj:]) - median(pre.y[:pj]) >= sub_thr:
                        keeps_rising = True
                        walk_base = median(pre.y[:pj])
            tail_level = median(logs[-max(3, n // 8):])
            base = m1
            if tail_level <= m1 + 0.35 * delta and not keeps_rising:
                # Rose and came back without a clean three-segment fit.
                onset = departure_onset(times, smooth, base + 0.4 * delta, j)
                return ("spike_recovery", onset)
            if keeps_rising:
                # A rise departs from baseline: locate the departure.
                onset = rise_onset(s, times, smooth, walk_base, sigma)
                return ("sustained_rise", onset)
            # A step's transition is abrupt: walk back at half the step size
            # so baseline wiggle below that cannot pull the onset early.
            onset = departure_onset(times, smooth, base + 0.45 * delta, n - 1)
            return ("step_stable", onset)

    # Gradual climb with no single dominant shift.
    lin = s.linear_sse()
    if isinstance(lin, tuple):
        sse_l, slope, my, mx = lin
        span = times[-1] - times[0]
        q = max(4, n // 4)
        if (slope > 0 and math.exp(slope * span) >= 1.32 and sse_l <= 0.78 * sse0
                and median(logs[-q:]) - median(logs[:q]) >= max(0.15, 2.0 * sigma)):
            base = median(logs[:max(5, n // 6)])
            onset = rise_onset(s, times, smooth, base, sigma)
            return ("sustained_rise", onset)
    return None


def strip_transients(ct, cy):
    """Remove restart transients from the clean series.

    A transient is a short run of elevated readings that decays steadily
    back to the local baseline, either at the very start of the series or
    immediately after a long gap in active readings (a restart). A genuine
    step after a restart stays up, and a genuine spike does not decay
    monotonically from its first reading, so neither is stripped.
    """
    n = len(ct)
    if n < 14:
        return ct, cy
    sy = med3(cy)
    drop = [False] * n

    def decay_run(start, base):
        """End index (exclusive) of a decaying elevated run, or None."""
        if sy[start] <= base + 0.17:
            return None
        e = start
        while e < n and e - start < 8:
            if sy[e] <= base + 0.13:
                return e if e > start else None
            if e > start and sy[e] > sy[e - 1] + 0.05:
                return None
            e += 1
        return None

    end = decay_run(0, median(cy[:12]))
    if end:
        for i in range(end):
            drop[i] = True
    for i in range(1, n):
        if ct[i] - ct[i - 1] > 7 and not drop[i]:
            local_base = median(cy[max(0, i - 8):i])
            end = decay_run(i, local_base)
            if end:
                for k in range(i, end):
                    drop[k] = True
    if not any(drop) or sum(drop) > n - 10:
        return ct, cy
    return ([t for t, d in zip(ct, drop) if not d],
            [y for y, d in zip(cy, drop) if not d])


def bin_series(times, logs, cap=360):
    """Equal-count bins (median time, median log) when the series is long."""
    n = len(times)
    if n <= cap:
        return times, logs
    per = (n + cap - 1) // cap
    bt, by = [], []
    for a in range(0, n, per):
        bt.append(median(times[a:a + per]))
        by.append(median(logs[a:a + per]))
    return bt, by


def classify(times, values):
    active = split_floor(times, values)
    if len(active) < 15:
        return ("insufficient_data", None)
    if active[-1][0] - active[0][0] < 14:
        return ("insufficient_data", None)

    at = [p[0] for p in active]
    av = [p[1] for p in active]
    flags = glitch_flags(av)
    clean = [(t, v) for (t, v), g in zip(active, flags) if not g]
    if len(clean) < 10:
        return ("no_change", None)
    ct = [p[0] for p in clean]
    cy = [math.log(p[1]) for p in clean]
    ct, cy = strip_transients(ct, cy)
    if len(ct) < 10:
        return ("no_change", None)
    sigma = noise_sigma(cy)

    # Rule C: an upward departure confined to the very end.
    if len(ct) > 12:
        head = [math.exp(y) for y in cy[:-10]]
        base_v = median(head)
        elev = base_v * math.exp(max(0.16, 3.0 * sigma))
        smooth_v = [math.exp(v) for v in med3(cy)]
        k = 0
        for v in reversed(smooth_v):
            if v > elev:
                k += 1
            else:
                break
        if 2 <= k <= 5:
            tail_first = ct[len(ct) - k]
            pre_times = [t for t in at if t < tail_first]
            if pre_times:
                mid = 0.5 * (pre_times[-1] + tail_first)
                if at[-1] - mid < 7:
                    prefix = detect_change(*bin_series(ct[:-k], cy[:-k]), sigma) \
                        if len(ct[:-k]) >= 10 else None
                    if prefix is None:
                        return ("insufficient_data", None)
                    return prefix

    bt, by = bin_series(ct, cy)
    found = detect_change(bt, by, sigma)
    if found is None:
        return ("no_change", None)
    label, onset = found
    onset = min(max(onset, times[0]), times[-1])
    return (label, onset)


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(in_dir)):
        if not name.endswith(".in"):
            continue
        with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
            case = json.loads(fh.readline())
        label, onset = classify(case["timestamps"], case["values"])
        answer = {"label": label, "onset_time": onset}
        out_path = os.path.join(out_dir, name[:-3] + ".out")
        with open(out_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(answer) + "\n")


if __name__ == "__main__":
    main()
