"""Score the reverberation_probe task from an engine's spikes (shared yardstick).

    python bench/tasks/reverberation_probe/score.py \
        --inputs bench/tasks/reverberation_probe/inputs/cut_in --spikes spikes.jsonl.gz

The engine only has to write the spikes; every metric is computed here, so all
themes measure the same way.  Spikes file: gzip (or plain) JSON lines, one per
episode::

    {"episode": 0, "n_units": 128, "spikes": [[3001.4, 17], [3002.0, 3], ...]}

``spikes`` lists ``[time_ms, unit]`` with ``unit`` in ``0 .. n_units-1`` and time from
the episode start.  Only the Python standard library is used.  The metric names and
their meaning are in README.md.
"""

from __future__ import annotations

import argparse
import gzip
import json
import math
from pathlib import Path
from statistics import median

BIN_MS = 10.0
GRACE_MS = 20.0  # right after an input ends, still counted as the input's own firing
RESP_MS = 60.0  # after a stroke ends, still counted as its response (stream)
QUIET_BINS = 5
RUNAWAY_RATE = 0.5  # spikes per unit per 10 ms bin
EXTRA_SPIKES = 2  # a unit "fires extra" with at least this many spikes over its control


def floor_per_bin(n_units: int) -> float:
    """Population excess per bin that still counts as 'going' (3 spikes on 128 units)."""
    return 3.0 * n_units / 128.0


def load_jsonl(path: Path) -> list[dict]:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def unit_counts(spikes: list, n: int, t0: float, t1: float) -> list[int]:
    out = [0] * n
    for t, u in spikes:
        if t0 <= t < t1:
            out[int(u)] += 1
    return out


def pop_bins(spikes: list, t0: float, t1: float) -> list[int]:
    nb = max(0, int(math.ceil((t1 - t0) / BIN_MS)))
    out = [0] * nb
    for t, _ in spikes:
        if t0 <= t < t1:
            out[min(nb - 1, int((t - t0) // BIN_MS))] += 1
    return out


def first_streak(mask: list[bool], k: int) -> int | None:
    run = 0
    for i, v in enumerate(mask):
        run = run + 1 if v else 0
        if run >= k:
            return i - k + 1
    return None


def lifetime_ms(stim: list, ctrl: list, n: int, t0: float, t1: float) -> float:
    """From t0 (input end) until the excess over the control stays at the floor for
    QUIET_BINS bins, or the stimulus run starts running away; capped at t1 - t0."""
    s = pop_bins(stim, t0, t1)
    c = pop_bins(ctrl, t0, t1)
    floor = floor_per_bin(n)
    died = first_streak([a - b <= floor for a, b in zip(s, c, strict=True)], QUIET_BINS)
    runaway = first_streak([a / n > RUNAWAY_RATE for a in s], QUIET_BINS)
    events = [e for e in (died, runaway) if e is not None]
    return (min(events) if events else len(s)) * BIN_MS


def ran_away(spikes: list, n: int, t0: float, t1: float) -> bool:
    """Population above RUNAWAY_RATE for QUIET_BINS bins between t0 and t1."""
    return (
        first_streak([a / n > RUNAWAY_RATE for a in pop_bins(spikes, t0, t1)], QUIET_BINS)
        is not None
    )


def excess(stim: list, ctrl: list, n: int, t0: float, t1: float) -> list[int]:
    a = unit_counts(stim, n, t0, t1)
    b = unit_counts(ctrl, n, t0, t1)
    return [x - y for x, y in zip(a, b, strict=True)]


def spread(
    stim: list, ctrl: list, n: int, inp: tuple[float, float], after: tuple[float, float]
) -> tuple[float, float]:
    """(units firing extra after the input, of those the ones not firing extra during it)."""
    during = excess(stim, ctrl, n, inp[0], inp[1] + GRACE_MS)
    later = excess(stim, ctrl, n, inp[1] + GRACE_MS, after[1])
    extra = [v >= EXTRA_SPIKES for v in later]
    new = [e and d <= 0 for e, d in zip(extra, during, strict=True)]
    return sum(extra) / n, sum(new) / n


def _cos_dist(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 1.0
    return 1.0 - sum(x * y for x, y in zip(a, b, strict=True)) / (na * nb)


def _even(pool: list, m: int) -> list:
    """m items spread evenly over pool (deterministic)."""
    return [pool[(i * len(pool)) // m] for i in range(m)]


def decode_accuracy(samples: list[tuple[int, object, str, list[int]]]) -> float:
    """Leave-one-seed-out nearest centroid (cosine).  samples: (seed, group, label, vector).
    Centroids come only from other seeds and the same group, and every label's centroid
    is made from the same number of samples (a centroid of more samples sits closer to
    any noisy vector, which would turn the decoder into a majority vote).  Two labels; a
    tie counts as half right, so chance is 0.5."""
    labels = sorted({s[2] for s in samples})
    scores: list[float] = []
    for seed, group, label, vec in samples:
        pools = {
            lab: [v for s, g, lb, v in samples if s != seed and g == group and lb == lab]
            for lab in labels
        }
        m = min(len(p) for p in pools.values())
        if m == 0:
            continue
        dist = {}
        for lab, pool in pools.items():
            chosen = _even(pool, m)
            centroid = [sum(col) / m for col in zip(*chosen, strict=True)]
            dist[lab] = _cos_dist(vec, centroid)
        best_other = min(d for lab, d in dist.items() if lab != label)
        if dist[label] == best_other:
            scores.append(0.5)
        else:
            scores.append(1.0 if dist[label] < best_other else 0.0)
    return sum(scores) / len(scores) if scores else float("nan")


def score(inputs: Path, spikes_path: Path) -> dict[str, float]:
    episodes = load_jsonl(inputs / "episodes.jsonl")
    by_ep = {row["episode"]: row for row in load_jsonl(spikes_path)}
    n = int(next(iter(by_ep.values()))["n_units"])
    spikes = {e["episode"]: by_ep[e["episode"]]["spikes"] for e in episodes}
    control = {e["seed"]: e["episode"] for e in episodes if e["kind"] == "control"}
    # the settling time at the start is not scored: the engine may still be finding its level
    runaway = sum(
        ran_away(spikes[e["episode"]], n, e["settle_ms"], e["duration_ms"]) for e in episodes
    )
    metrics: dict[str, float] = {"runaway_fraction": runaway / len(episodes)}
    stim_eps = [e for e in episodes if e["kind"] == "stimulus"]

    if "sequence" in episodes[0]:  # stream
        lifetimes, extras, news = [], [], []
        after_s, lag_s = [], {1: [], 2: []}
        for e in stim_eps:
            s, c = spikes[e["episode"]], spikes[control[e["seed"]]]
            order, strokes = e["sequence"], e["strokes"]
            for k, (t0, t1) in enumerate(strokes):
                nxt = strokes[k + 1][0] if k + 1 < len(strokes) else e["duration_ms"]
                lifetimes.append(lifetime_ms(s, c, n, t1, nxt))
                a, b = spread(s, c, n, (t0, t1), (t1, nxt))
                extras.append(a)
                news.append(b)
                after_s.append((e["seed"], None, order[k], excess(s, c, n, t1 + GRACE_MS, nxt)))
                resp = excess(s, c, n, t0, t1 + RESP_MS)
                # compare only responses whose more recent strokes went the same way, so
                # the decoder cannot use strokes k .. k-lag+1 in place of stroke k-lag
                for lag in (1, 2):
                    if k >= lag:
                        group = tuple(order[k - lag + 1 : k + 1])
                        lag_s[lag].append((e["seed"], group, order[k - lag], resp))
        metrics.update(
            lifetime_ms=median(lifetimes),
            spread_after_fraction=sum(extras) / len(extras),
            spread_new_fraction=sum(news) / len(news),
            content_after_accuracy=decode_accuracy(after_s),
            content_lag1_accuracy=decode_accuracy(lag_s[1]),
            content_lag2_accuracy=decode_accuracy(lag_s[2]),
        )
        return metrics

    w = episodes[0]["windows"]
    inp, after = tuple(w["input"]), tuple(w["after"])
    lifetimes, extras, news, after_s, probe_s, novel = [], [], [], [], [], []
    for e in stim_eps:
        s, c = spikes[e["episode"]], spikes[control[e["seed"]]]
        lifetimes.append(lifetime_ms(s, c, n, inp[1], after[1]))
        a, b = spread(s, c, n, inp, after)
        extras.append(a)
        news.append(b)
        after_s.append((e["seed"], None, e["label"], excess(s, c, n, inp[1] + GRACE_MS, after[1])))
        if "probe" in w:
            p = excess(s, c, n, *w["probe"])
            probe_s.append((e["seed"], None, e["label"], p))
            novel.append(sum(v >= EXTRA_SPIKES for v in p) / n)
    metrics.update(
        lifetime_ms=median(lifetimes),
        spread_after_fraction=sum(extras) / len(extras),
        spread_new_fraction=sum(news) / len(news),
        content_after_accuracy=decode_accuracy(after_s),
    )
    if probe_s:
        metrics.update(
            probe_novel_fraction=sum(novel) / len(novel),
            content_probe_accuracy=decode_accuracy(probe_s),
        )
    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", type=Path, required=True)
    parser.add_argument("--spikes", type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(score(args.inputs, args.spikes), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
