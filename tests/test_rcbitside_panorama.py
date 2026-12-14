import sys
from pathlib import Path

import numpy as np
import pytest

from rcbitside_ysfx import engine_phase, k_for, mid_ok, mono, motion_hops, needs_ysfx, run, wrap180

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import rcbitside_oracle as O  # noqa: E402

pytestmark = needs_ysfx

CHATGPT = [(20, 25), (400, 60), (2000, 120), (6000, 160), (11000, 180)]
AIR = [(20, 90), (400, -90), (2000, 90), (6000, -90), (11000, 90)]
CH = 96256            # = 188 * 512


def pts_settings(points):
    s = {}
    for i, (f, a) in enumerate(points):
        s[21 + 2 * i] = f
        s[22 + 2 * i] = a
    return s


def side(y):
    return (y[0] - y[1]) / 2


@pytest.mark.parametrize("sr", [48000, 96000])
@pytest.mark.parametrize("points,curve,center", [(CHATGPT, 0, 100), (AIR, 0, 100), (AIR, 1, 100),
                                                 (CHATGPT, 0, 40), (AIR, 1, 0)])
def test_jsfx_matches_oracle(sr, points, curve, center):
    x = mono(sr, 2.0)
    st = {1: 0, 10: 1, 12: curve, 13: center, **pts_settings(points)}
    y, h = run(sr, x, st)
    lat = int(h.read_var("LAT"))
    ker = O.pan_kernel(sr, points, "zones" if curve == 0 else "smooth", center / 100)
    ref = 2 ** h.read_var("slider11") * O.side_from_mid(x[0], ker)
    s = side(y)
    a = 3 * lat
    err = np.max(np.abs(s[a:] - ref[a - lat:len(ref) - lat]))
    assert err <= 1e-9 * np.max(np.abs(x))


def test_mid_untouched_with_panorama():
    sr = 48000
    x = mono(sr, 1.0)
    y, h = run(sr, x, {1: 1, 10: 1})
    assert mid_ok(y, x, int(h.read_var("LAT")))


def test_valid_without_playback():
    _, h = run(48000, mono(48000, 0.0), {10: 1}, play=False)
    assert h.read_var("kern_gen") >= 1


def test_unrelated_slider_no_rebuild():
    sr = 48000
    x = mono(sr, 2.0)
    y, h = run(sr, x, {10: 1}, ((CH - 48128, 2, -4), (CH, 2, -6), (CH + 512 * 10, 11, -3)))
    g0 = h.read_var("kern_gen")
    _, h2 = run(sr, x, {10: 1})
    assert g0 == h2.read_var("kern_gen")


def test_width_and_panorama_add():
    sr = 48000
    x = mono(sr, 1.5)
    a, _ = run(sr, x, {1: 1, 10: 0})
    b, _ = run(sr, x, {1: 0, 10: 1})
    c, _ = run(sr, x, {1: 1, 10: 1})
    assert np.max(np.abs(side(c) - side(a) - side(b))) <= 1e-9


def test_point_change_smooth():
    """P3 120 -> -90 (shortest way +150): the engine angle moves <= 20 deg per hop, 8 hops, the
    Side of a pure sine in the P3 zone keeps its level (dip >= -0.15 dB) and ends on the oracle."""
    sr = 48000
    K = k_for(sr)
    n = 4 * sr
    f0 = 3000.0                    # inside the P3 zone (2000..6000)
    m = 0.5 * np.sin(2 * np.pi * f0 * np.arange(n) / sr)
    x = np.vstack([m, m])
    gens, phs = [], []

    def probe(h, s, e):
        gens.append(h.read_var("kern_gen"))
        phs.append(engine_phase(h))
    y, h = run(sr, x, {1: 0, 10: 1}, ((CH, 26, -90),), probe=probe)
    gens = np.array(gens)
    new = list(CHATGPT)
    new[2] = (2000, -90)
    assert gens[-1] - gens[CH // 512 - 1] == motion_hops(sr, CHATGPT, new)   # per-bin rule
    steps = [np.max(np.abs(wrap180(b - a))) for a, b in zip(phs, phs[1:])]
    assert max(steps) <= 20 + 1e-9
    s = side(y)
    lat = int(h.read_var("LAT"))
    g = 2 ** -2.5 * 0.5
    win = int(sr / f0 * 8)
    seg = s[CH:CH + 12 * K]
    # RMS over whole periods (a sample max misses the peak by up to -0.17 dB at 16 samples/period)
    env = np.array([np.sqrt(2 * np.mean(seg[i:i + win] ** 2)) for i in range(0, len(seg) - win, win)])
    assert 20 * np.log10(np.min(env) / g) >= -0.15
    pts = list(CHATGPT)
    pts[2] = (2000, -90)
    ref = 2 ** -2.5 * O.side_from_mid(m, O.pan_kernel(sr, pts, "zones"))
    a0 = CH + 12 * K
    assert np.max(np.abs(s[a0:] - ref[a0 - lat:n - lat])) <= 1e-9


def test_idle_engine_switch_on():
    sr = 48000
    x = mono(sr, 8.0)
    ffts = []
    on = 469 * 512                                       # ~5 s, a block boundary
    y, h = run(sr, x, {1: 0, 10: 0}, ((on, 10, 1),),
               probe=lambda h, s, e: ffts.append(h.read_var("n_fft")))
    assert ffts[on // 512 - 1] == 0                      # idle: no FFT while off
    lat = int(h.read_var("LAT"))
    ref = 2 ** -2.5 * O.side_from_mid(x[0], O.pan_kernel(sr, CHATGPT, "zones"))
    a = on + 2 * lat
    assert np.max(np.abs(side(y)[a:] - ref[a - lat:len(ref) - lat])) <= 1e-9


def test_staged_build_no_spike():
    """tools/rcbitside_bench.py --check: worst block <= 0.6 ms at 96 k / 128 (also with a point
    angle automated every 50 ms), neutral instance avg <= 0.3 % of a core."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import rcbitside_bench
    assert rcbitside_bench.main(["--check"]) == 0
