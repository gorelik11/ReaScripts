"""Dima 2026-12-14: Panorama Center (scales the in-phase part of the Panorama Side: removes
the real L/R lean, Mid untouched) and a mono-safe static high shelf (Side, or L/R mirrored:
near ear shelf, far ear 2 - shelf, so L + R stays exact)."""
import math

import numpy as np
import pytest

from rcbitside_ysfx import mid_ok, mono, needs_ysfx, run

pytestmark = needs_ysfx
SR = 48000
GPT = {10: 1, 11: -1, 12: 0}            # Panorama on (ChatGPT map default), level -1 bit


def tone(f, sec=2.0):
    n = np.arange(int(sec * SR))
    x = 0.3 * np.sin(2 * np.pi * f * n / SR)
    return np.vstack([x, x])


def test_center_default_is_unchanged():
    x = mono(SR, 1.0)
    y0, _ = run(SR, x, dict(GPT))
    y1, _ = run(SR, x, {**GPT, 13: 100})
    assert np.array_equal(y0, y1)


def test_center_zero_removes_lean():
    x = tone(400)                                          # measured lean +6.6 dB at c = 100
    _, h = run(SR, x, {1: 0, **GPT, 13: 100})
    assert abs(h.read_var("m_bal_db")) > 1
    _, h = run(SR, x, {1: 0, **GPT, 13: 0})
    assert abs(h.read_var("m_bal_db")) < 0.05


def test_center_keeps_mid_and_moves_smoothly():
    x = mono(SR, 2.0)
    y, h = run(SR, x, {1: 0, **GPT}, ((47 * 512, 13, 0),))
    assert mid_ok(y, x, int(h.read_var("LAT")))


def band_db(sig, ref, lo, hi):
    a = np.abs(np.fft.rfft(sig)) ** 2
    b = np.abs(np.fft.rfft(ref)) ** 2
    f = np.fft.rfftfreq(len(sig), 1 / SR)
    m = (f >= lo) & (f <= hi)
    return 10 * math.log10(a[m].sum() / b[m].sum())


def noise(sec=2.0):
    n = np.random.default_rng(5).standard_normal(int(sec * SR)) * 0.1
    return np.vstack([n, n])


SHELF = {60: 1, 62: 3000, 63: 0.707, 64: 0, 65: 50, 66: 1}       # +0.5 bit above ~3 kHz


def test_shelf_on_side():
    x = noise()
    base = {1: 1, 2: -2.5}
    y0, h = run(SR, x, base)
    y1, _ = run(SR, x, {**base, **SHELF, 61: 0})
    lat = int(h.read_var("LAT"))
    s0 = (y0[0] - y0[1])[lat + SR // 4:] / 2
    s1 = (y1[0] - y1[1])[lat + SR // 4:] / 2
    assert band_db(s1, s0, 12000, 18000) == pytest.approx(0.5 * 6.0206, abs=0.15)
    assert band_db(s1, s0, 50, 300) == pytest.approx(0, abs=0.1)
    assert mid_ok(y1, x, lat)


@pytest.mark.parametrize("side,near", [(1, 0), (2, 1)])
def test_shelf_left_right_mirror(side, near):
    x = noise()
    y, h = run(SR, x, {1: 0, **SHELF, 61: side, 64: -1, 65: 0})   # near ear -1 bit
    lat = int(h.read_var("LAT"))
    ref = x[0, SR // 4: -lat]
    yn, yf = y[near, lat + SR // 4:], y[1 - near, lat + SR // 4:]
    assert band_db(yn, ref, 12000, 18000) == pytest.approx(-6.0206, abs=0.15)
    assert band_db(yf, ref, 12000, 18000) == pytest.approx(20 * math.log10(1.5), abs=0.15)
    assert band_db(yn, ref, 50, 300) == pytest.approx(0, abs=0.1)
    assert mid_ok(y, x, lat)


def test_shelf_gain_formula():
    x = noise()
    y, h = run(SR, x, {1: 0, **SHELF, 61: 1, 64: -1, 65: 50, 66: 0.5})   # (-1+0.5)*0.5 bit
    lat = int(h.read_var("LAT"))
    g = band_db(y[0, lat + SR // 4:], x[0, SR // 4: -lat], 12000, 18000)
    assert g == pytest.approx(-0.25 * 6.0206, abs=0.15)


def test_shelf_off_returns_bit_exact_and_switch_is_ramped():
    x = noise(2.0)
    y0, h = run(SR, x, {1: 1})
    on = 47 * 512
    y1, _ = run(SR, x, {1: 1, **SHELF, 60: 0}, ((on, 60, 1), (94 * 512, 60, 0)))
    assert np.array_equal(y0[:, SR + SR // 4:], y1[:, SR + SR // 4:])      # off again: exact
    lat = int(h.read_var("LAT"))
    d = np.abs(y1[0] - y0[0])
    t = on                          # the shelf works on the output: no LAT
    assert d[t: t + 24].max() < 0.25 * d[t + 240: t + 2000].max()       # 5 ms ramp, no step


@pytest.mark.parametrize("side,ch", [(1, 0), (2, 1)])
def test_shelf_without_mirror_leaves_other_side_untouched(side, ch):
    """Dima 15:21: 'Mirror' off = only the chosen side gets the shelf (a gentle cut on one
    side); the other channel is bit-identical to the shelf-off output."""
    x = noise()
    base = {1: 1, 2: -2.5}
    y0, h = run(SR, x, base)
    y1, _ = run(SR, x, {**base, **SHELF, 61: side, 64: -1, 65: 0, 67: 0})
    lat = int(h.read_var("LAT"))
    assert np.array_equal(y1[1 - ch], y0[1 - ch])
    a = lat + SR // 4
    assert band_db(y1[ch, a:], y0[ch, a:], 12000, 18000) == pytest.approx(-6.0206, abs=0.15)
    assert band_db(y1[ch, a:], y0[ch, a:], 50, 300) == pytest.approx(0, abs=0.1)


def test_mirror_default_on():
    x = noise()
    y, h = run(SR, x, {1: 0, **SHELF, 61: 1, 64: -1, 65: 0})
    assert mid_ok(y, x, int(h.read_var("LAT")))


def test_mono_lamp_off_for_one_sided_shelf():
    _, h = run(SR, noise(), {1: 0, **SHELF, 61: 1, 64: -1, 65: 0, 67: 0})
    assert h.read_var("m_mono_exact") == 0
    _, h = run(SR, noise(), {1: 0, **SHELF, 61: 1, 64: -1, 65: 0, 67: 1})
    assert h.read_var("m_mono_exact") == 1


# ---- Max tilt (Dima 2026-12-14 15:50): per bin, the in-phase part is reduced just enough
# that |L/R level difference| <= Max tilt dB; 0 = Off.
def test_max_tilt_off_is_unchanged():
    x = mono(SR, 1.0)
    y0, _ = run(SR, x, dict(GPT))
    y1, _ = run(SR, x, {**GPT, 14: 0})
    assert np.array_equal(y0, y1)


@pytest.mark.parametrize("f", [100, 400, 11000])
def test_max_tilt_limits_balance(f):
    st = {1: 0, 10: 1, 11: 0, 12: 1}                        # Level 0 bit: extreme
    _, h = run(SR, tone(f), st)
    assert abs(h.read_var("m_bal_db")) > 4
    _, h = run(SR, tone(f), {**st, 14: 3})
    assert abs(h.read_var("m_bal_db")) <= 3.05
    assert abs(h.read_var("m_bal_db")) >= 2.9                # only as much as needed


def test_max_tilt_matches_oracle_and_keeps_mid():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import rcbitside_oracle as O
    x = mono(SR, 2.0)
    y, h = run(SR, x, {1: 0, 10: 1, 11: -0.5, 12: 1, 13: 80, 14: 2})
    lat = int(h.read_var("LAT"))
    pts = [(20, 25), (400, 60), (2000, 120), (6000, 160), (11000, 180)]
    ker = O.pan_kernel(SR, pts, "smooth", 0.8, -0.5, 2.0)
    ref = 2 ** -0.5 * O.side_from_mid(x[0], ker)
    s = (y[0] - y[1]) / 2
    a = 3 * lat
    assert np.max(np.abs(s[a:] - ref[a - lat:len(ref) - lat])) <= 1e-9 * np.max(np.abs(x))
    assert mid_ok(y, x, lat)


# ---- Compensation switch (Dima 2026-12-14): one checkbox for Center + Max tilt (A/B)
def test_compensation_off_equals_neutral_settings():
    x = mono(SR, 1.0)
    st = {1: 0, 10: 1, 11: 0, 12: 1}
    y0, _ = run(SR, x, {**st, 13: 100, 14: 0})
    y1, _ = run(SR, x, {**st, 13: 30, 14: 3, 15: 0})
    assert np.array_equal(y0, y1)


def test_compensation_on_by_default():
    st = {1: 0, 10: 1, 11: 0, 12: 1, 14: 3}
    _, h = run(SR, tone(400), st)
    assert abs(h.read_var("m_bal_db")) <= 3.05


def test_compensation_toggle_is_smooth_and_keeps_mid():
    x = mono(SR, 2.0)
    y, h = run(SR, x, {1: 0, 10: 1, 11: 0, 12: 1, 13: 0}, ((47 * 512, 15, 0),))
    assert mid_ok(y, x, int(h.read_var("LAT")))
    assert h.read_var("kern_gen") >= 3            # glides over several hops


# ---- Panorama Low Cut (Dima 2026-12-14): LR4-shaped magnitude (f/fc)^4/(1+(f/fc)^4) baked into
# the Panorama kernel (zero phase, no CPU), Off/150/300/500 Hz
def test_low_cut_off_is_unchanged():
    x = mono(SR, 1.0)
    y0, _ = run(SR, x, dict(GPT))
    y1, _ = run(SR, x, {**GPT, 16: 0})
    assert np.array_equal(y0, y1)


def test_low_cut_removes_bass_side_only():
    x = noise(3.0)
    st = {1: 0, 10: 1, 11: -1, 12: 1}
    y0, h = run(SR, x, st)
    y1, _ = run(SR, x, {**st, 16: 2})                       # 300 Hz
    lat = int(h.read_var("LAT"))
    a = 3 * lat
    s0 = (y0[0] - y0[1])[a:] / 2
    s1 = (y1[0] - y1[1])[a:] / 2
    assert band_db(s1, s0, 20, 60) < -30
    assert band_db(s1, s0, 290, 310) == pytest.approx(-6.02, abs=0.5)
    assert band_db(s1, s0, 3000, 8000) == pytest.approx(0, abs=0.05)
    assert mid_ok(y1, x, lat)


def test_low_cut_matches_oracle_with_tilt():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import rcbitside_oracle as O
    x = mono(SR, 2.0)
    y, h = run(SR, x, {1: 0, 10: 1, 11: -0.5, 12: 1, 13: 80, 14: 2, 16: 1})
    lat = int(h.read_var("LAT"))
    pts = [(20, 25), (400, 60), (2000, 120), (6000, 160), (11000, 180)]
    ker = O.pan_kernel(SR, pts, "smooth", 0.8, -0.5, 2.0, 150)
    ref = 2 ** -0.5 * O.side_from_mid(x[0], ker)
    s = (y[0] - y[1]) / 2
    a = 3 * lat
    assert np.max(np.abs(s[a:] - ref[a - lat:len(ref) - lat])) <= 1e-9 * np.max(np.abs(x))
