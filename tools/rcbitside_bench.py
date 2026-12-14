"""CPU benchmark of RCBitSide in ysfx (the same EEL2 as REAPER).

    ~/.venvs/madmom/bin/python tools/rcbitside_bench.py [--sr 96000] [--block 128] [--check]

Per scenario: average % of one core and the worst block time, with the host's own per-block
cost (an empty JSFX) subtracted, best of 3 runs.  Targets (plan, Freqphaser 1.4 D1-D4):
neutral avg <= 0.3 %; every block <= 0.6 ms, also while a point angle is automated.
"""
import argparse
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from rcbitside_ysfx import PLUGIN, JsfxHost  # noqa: E402

EMPTY = "desc:empty\nin_pin:L\nin_pin:R\nout_pin:L\nout_pin:R\n@sample\nspl0=spl0;\n"
SCENARIOS = {
    "neutral (all off)": ({1: 0}, None),
    "width": ({1: 1}, None),
    "width + linear HP": ({1: 1, 5: 2, 6: 1}, None),
    "panorama": ({10: 1}, None),
    "all on (phase ITD)": ({1: 1, 10: 1, 40: 1, 41: 0.5, 43: 1}, None),
    "panorama, P3 automated": ({10: 1}, 26),
    "all on, P3 automated": ({1: 1, 5: 2, 6: 1, 10: 1, 40: 1, 41: 0.5, 43: 1}, 26),
}
TARGET_NEUTRAL_PCT = 0.3
TARGET_WORST_MS = 0.6


def _times(plugin, sr, block, settings, automate, x):
    h = JsfxHost(str(plugin), srate=sr, block=block)
    h.play()
    for n, v in settings.items():
        h.host_slider(n, v)
    h.process(np.zeros((2, sr)))
    every = max(1, int(sr * 0.05 / block))          # a new value every 50 ms
    ts = []
    for k, i in enumerate(range(0, x.shape[1], block)):
        if automate and k % every == 0:
            h.host_slider(automate, ((k // every) * 37) % 360 - 180)
        t = time.perf_counter()
        h.process(x[:, i:i + block])
        ts.append(time.perf_counter() - t)
    return np.array(ts)


def measure(sr=96000, block=128, seconds=6.0, reps=3):
    x = np.random.default_rng(1).standard_normal((2, int(sr * seconds))) * 0.1
    with tempfile.TemporaryDirectory() as d:
        empty = Path(d) / "empty.jsfx"
        empty.write_text(EMPTY)
        base = min((_times(empty, sr, block, {}, None, x) for _ in range(reps)), key=np.sum)
    host = float(np.median(base))
    out = {}
    for name, (settings, automate) in SCENARIOS.items():
        runs = [_times(PLUGIN, sr, block, settings, automate, x) for _ in range(reps)]
        ts = np.maximum(min(runs, key=np.sum) - host, 0)
        out[name] = (100 * ts.sum() / seconds, 1000 * ts.max(), 1000 * np.percentile(ts, 99))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--sr", type=int, default=96000)
    ap.add_argument("--block", type=int, default=128)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    res = measure(a.sr, a.block)
    ok = True
    print(f"RCBitSide, {a.sr} Hz, block {a.block} (budget {1000 * a.block / a.sr:.2f} ms)")
    for name, (pct, worst, p99) in res.items():
        bad = worst > TARGET_WORST_MS or (name.startswith("neutral") and pct > TARGET_NEUTRAL_PCT)
        ok &= not bad
        print(f"  {name:26s} avg {pct:6.3f} %   p99 {p99:6.3f} ms   worst {worst:6.3f} ms"
              f"{'   OVER TARGET' if bad else ''}")
    if a.check:
        print("CHECK", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
