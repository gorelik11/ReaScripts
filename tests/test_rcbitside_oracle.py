"""Tests for tools/rcbitside_oracle.py -- the RCBitSide kernel reference."""
import math
import os
import sys

import numpy as np
import pytest
from scipy.interpolate import PchipInterpolator

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import rcbitside_oracle as O  # noqa: E402

DEFAULTS = [(20, 25), (400, 60), (2000, 120), (6000, 160), (11000, 180)]
AIR = [(20, 90), (400, -90), (2000, 90), (6000, -90), (11000, 90)]


def _db_mag(kernel, sr, fmin=100.0, fmax=16000.0):
    K = len(kernel)
    N = 8 * K
    X = np.fft.rfft(kernel, N)
    f = np.arange(len(X)) * sr / N
    sel = (f >= fmin) & (f <= fmax)
    return f[sel], 20 * np.log10(np.abs(X[sel]))


def test_k_for():
    assert O.k_for(44100) == 2048
    assert O.k_for(48000) == 2048
    assert O.k_for(88200) == 4096
    assert O.k_for(96000) == 4096
    assert O.k_for(192000) == 8192


def test_zones_hold_angle():
    sr, K = 48000, 2048
    f = np.array([300, 1000, 3500, 8000, 18000, 20], dtype=float)
    phi = O.phase_curve(f, DEFAULTS, "zones", sr, K)
    np.testing.assert_allclose(phi, [25, 60, 120, 160, 180, 25], rtol=0, atol=1e-12)


def _edges(fb, delta, sr, K):
    W = max(fb * (2 ** (1 / 12) - 2 ** (-1 / 12)), abs(delta) / 180 * 16 * sr / K)
    flo = (-W + math.sqrt(W * W + 4 * fb * fb)) / 2
    return flo, flo + W


def test_zones_border_geometric():
    sr, K = 48000, 2048
    flo, fhi = _edges(400, 35, sr, K)
    assert O.zone_edges(400, 35, sr, K) == pytest.approx((flo, fhi), abs=1e-9)
    assert flo * fhi == pytest.approx(400 * 400, rel=1e-12)
    phi = O.phase_curve(np.array([400.0]), DEFAULTS, "zones", sr, K)[0]
    assert phi == pytest.approx(42.5, abs=0.01)
    below = O.phase_curve(np.array([flo, flo * 0.99, 100.0]), DEFAULTS, "zones", sr, K)
    np.testing.assert_allclose(below, 25, rtol=0, atol=1e-12)
    above = O.phase_curve(np.array([fhi, fhi * 1.01, 1000.0]), DEFAULTS, "zones", sr, K)
    np.testing.assert_allclose(above, 60, rtol=0, atol=1e-12)
    mid = O.phase_curve(np.array([math.sqrt(flo * 400)]), DEFAULTS, "zones", sr, K)[0]
    assert 25 < mid < 60
    # big step at a low border: lower edge must stay above the 20 Hz point
    flo120, _ = O.zone_edges(120, 180, sr, K)
    assert flo120 > 20


def test_unsorted_points():
    sr = 48000
    shuffled = [DEFAULTS[i] for i in (3, 0, 4, 2, 1)]
    for curve in ("zones", "smooth"):
        a = O.pan_kernel(sr, DEFAULTS, curve)
        b = O.pan_kernel(sr, shuffled, curve)
        np.testing.assert_array_equal(a, b)


def test_duplicate_freq():
    sr = 48000
    dup = [(20, 25), (1000, 60), (1000, 120), (6000, 160)]
    sep = [(20, 25), (1000, 60), (1001, 120), (6000, 160)]
    assert O.sorted_points(dup) == [(20, 25), (1000, 60), (1001, 120), (6000, 160)]
    for curve in ("zones", "smooth"):
        a = O.pan_kernel(sr, dup, curve)
        b = O.pan_kernel(sr, sep, curve)
        assert np.all(np.isfinite(a))
        np.testing.assert_array_equal(a, b)


def test_sorted_points_stable_and_bumped():
    pts = [(500, 1), (100, 2), (500, 3), (500, 4)]
    assert O.sorted_points(pts) == [(100, 2), (500, 1), (501, 3), (502, 4)]


def test_angle_wrap():
    assert O.step(170, -170) == 20
    assert O.step(90, -90) == -180
    assert O.step(-90, 90) == 180
    assert O.step(-170, 170) == -20
    assert O.step(10, 50) == 40


@pytest.mark.parametrize("sr", [48000, 96000])
@pytest.mark.parametrize(
    "points,curve,tol",
    [
        pytest.param(DEFAULTS, "zones", 0.1, marks=pytest.mark.xfail(strict=True, reason=(
            "SPEC BOUND NOT MET: 0.178 dB dip at 398 Hz (44.1k: 0.176 dB). 400 Hz border, "
            "delta 35 deg -> W = 72.9 Hz = 3.1 bins; curvature ~ delta/W^2 too high for the "
            "Blackman window. W >= 16 bins for every border gives 0.037 dB."))),
        (AIR, "zones", 0.5),
        (AIR, "smooth", 0.5),
    ],
    ids=["defaults-zones", "air-zones", "air-smooth"],
)
def test_kernel_unity_per_bin(sr, points, curve, tol):
    h = O.pan_kernel(sr, points, curve)
    assert len(h) == O.k_for(sr)
    assert abs(h[0]) < 1e-15  # np.blackman(K+1)[0] = -1.4e-17, not exactly 0
    f, db = _db_mag(h, sr)
    worst = np.max(np.abs(db))
    assert worst <= tol, f"worst {worst:.4f} dB at {f[np.argmax(np.abs(db))]:.1f} Hz"


@pytest.mark.xfail(strict=True, reason=(
    "SPEC BOUND NOT MET: -0.705 dB at 102.5 Hz (44.1k: -0.665 dB); hole is -4.44 dB at 20.5 Hz. "
    "120 Hz border, delta 180 -> W = 375 Hz, f_lo = 35.1, f_hi = 410.1: log-f raised cosine "
    "is steep in Hz near f_lo. Linear-f v = (f - f_lo)/W gives 0.330 dB."))
def test_low_border_no_hole():
    sr = 48000
    pts = [(20, 90), (120, -90), (2000, 90), (6000, -90), (11000, 90)]
    h = O.pan_kernel(sr, pts, "zones")
    f, db = _db_mag(h, sr)
    worst = np.max(np.abs(db))
    assert worst <= 0.5, f"worst {worst:.4f} dB at {f[np.argmax(np.abs(db))]:.1f} Hz"


def _phase_mag_at(kernel, sr, freq):
    K = len(kernel)
    N = 8 * K
    X = np.fft.rfft(kernel, N)
    k = int(round(freq * N / sr))
    f = k * sr / N
    z = X[k] * np.exp(1j * 2 * np.pi * f * (K / 2) / sr)
    return math.degrees(np.angle(z)), abs(z)


def test_ipd_kernel():
    sr = 48000
    h = O.ipd_kernel(sr, 0.5, 1000)
    assert len(h) == 2048
    ph, mag = _phase_mag_at(h, sr, 300)
    assert ph == pytest.approx(-90, abs=1)
    assert mag == pytest.approx(1, abs=0.05)
    ph, mag = _phase_mag_at(O.ipd_kernel(sr, -0.5, 1000), sr, 300)
    assert ph == pytest.approx(90, abs=1)
    assert mag == pytest.approx(1, abs=0.05)
    assert np.all(O.ipd_kernel(sr, 0.0, 1000) == 0)
    # above fc*2^(1/3) the gain is gone
    _, mag_hi = _phase_mag_at(h, sr, 4000)
    assert mag_hi < 0.01


def test_lowpass():
    sr = 48000
    h = O.lowpass_kernel(sr, 1000)
    assert len(h) == 2048
    assert np.sum(h) == pytest.approx(1, abs=1e-12)
    N = 8 * len(h)
    X = np.abs(np.fft.rfft(h, N))
    f = np.arange(len(X)) * sr / N
    at_fc = 20 * np.log10(X[int(round(1000 * N / sr))])
    assert at_fc == pytest.approx(-6.02, abs=0.5)
    assert np.max(20 * np.log10(X[f > 3000] + 1e-300)) <= -80
    hp = O.highpass_kernel(sr, 1000)
    d = np.zeros(2048)
    d[1024] = 1
    np.testing.assert_allclose(hp + h, d, rtol=0, atol=1e-15)


def test_side_from_mid_alignment():
    K = 2048
    d = np.zeros(K)
    d[K // 2] = 1.0
    rng = np.random.default_rng(1)
    m = rng.standard_normal(5000)
    np.testing.assert_allclose(O.side_from_mid(m, d), m, rtol=0, atol=1e-15)
    assert len(O.side_from_mid(m[:100], d)) == 100


@pytest.mark.parametrize(
    "xs,ys",
    [
        ([0.0, 1.0], [3.0, -2.0]),
        ([0.0, 1.0, 2.5], [0.0, 1.0, 0.5]),
        (np.log([20, 400, 2000, 6000, 11000]), [25, 60, 120, 160, 180]),
        (np.log([20, 400, 2000, 6000, 11000]), [90, -90, 90, -90, 90]),
        ([0, 1, 2, 3, 4, 7], [0, 0, 1, 5, 5, 2]),
        ([0, 0.1, 3, 3.2], [0, 10, 11, 0]),
    ],
)
def test_pchip_matches_scipy(xs, ys):
    xs = np.asarray(xs, float)
    ys = np.asarray(ys, float)
    ref = PchipInterpolator(xs, ys)
    d = O.pchip_slopes(xs, ys)
    np.testing.assert_allclose(d, ref.derivative()(xs), rtol=0, atol=1e-12)
    xq = np.linspace(xs[0], xs[-1], 997)
    np.testing.assert_allclose(O.pchip_eval(xs, ys, d, xq), ref(xq), rtol=0, atol=1e-12)


def test_smooth_matches_scipy_and_holds():
    sr, K = 48000, 2048
    f = np.array([0.0, 5.0, 20.0, 100.0, 777.0, 5000.0, 11000.0, 20000.0])
    phi = O.phase_curve(f, DEFAULTS, "smooth", sr, K)
    ref = PchipInterpolator(np.log([p[0] for p in DEFAULTS]), [p[1] for p in DEFAULTS])
    exp = np.array([25, 25, 25, ref(math.log(100)), ref(math.log(777)),
                    ref(math.log(5000)), 180, 180], float)
    np.testing.assert_allclose(phi, exp, rtol=0, atol=1e-12)
