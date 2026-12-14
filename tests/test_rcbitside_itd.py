import math

import numpy as np
import pytest

from rcbitside_ysfx import host_io, mid_ok, mono, needs_ysfx, run, stereo

pytestmark = needs_ysfx
CH = 96256            # = 188 * 512


def test_time_zero_is_identity():
    sr = 48000
    x = stereo(sr, 1.0)
    y, h = run(sr, x, {1: 0, 40: 1, 41: 0, 43: 0})
    lat = int(h.read_var("LAT"))
    assert np.array_equal(y[:, lat:], host_io(x, sr)[:, :-lat])


def lowband(sig, sr, fc=500):
    F = np.fft.rfft(sig)
    F[np.fft.rfftfreq(len(sig), 1 / sr) > fc] = 0
    return np.fft.irfft(F, len(sig))


def test_time_shift_lag():
    sr = 96000
    x = mono(sr, 2.0)
    y, h = run(sr, x, {1: 0, 40: 1, 41: 0.5, 43: 0})
    lat = int(h.read_var("LAT"))
    st = 2 * lat
    Ll, Rl = lowband(y[0, st:], sr), lowband(y[1, st:], sr)
    c = np.correlate(Ll[:20000], Rl[:20000], "full")
    lag = np.argmax(c) - (20000 - 1)
    assert lag == 48                       # L lags R by 48 samples (tau = +0.5 ms)
    d = y[0, st:] - host_io(x, sr)[0, st - lat:x.shape[1] - lat]
    F = np.abs(np.fft.rfft(d)) ** 2
    Fx = np.abs(np.fft.rfft(x[0, st - lat:x.shape[1] - lat])) ** 2
    hi = np.fft.rfftfreq(len(d), 1 / sr) > 3000
    # Kaiser beta 10 sidelobes ~ -74 dB, x2 for lp[n-d] - lp[n]: measured -77.5 dB
    assert 10 * np.log10(F[hi].sum() / Fx[hi].sum()) <= -75


@pytest.mark.parametrize("f,expect_db", [(250, -0.69), (500, -3.01)])
def test_time_mono_comb(f, expect_db):
    sr = 96000
    n = 2 * sr
    m = 0.5 * np.sin(2 * np.pi * f * np.arange(n) / sr)
    x = np.vstack([m, m])
    y, h = run(sr, x, {1: 0, 40: 1, 41: 0.5, 43: 0})
    lat = int(h.read_var("LAT"))
    mono_sum = (y[0] + y[1])[3 * lat:]
    g = np.sqrt(2 * np.mean(mono_sum ** 2)) / (2 * 0.5)
    assert abs(20 * np.log10(g) - expect_db) <= 0.3
    assert abs(20 * np.log10(g) - 20 * np.log10(abs(math.cos(math.pi * f * 0.0005)))) <= 0.3


def test_time_tau_change_no_click():
    sr = 96000
    x = mono(sr, 3.0)
    y, h = run(sr, x, {1: 0, 40: 1, 41: 0.2, 43: 0}, ((CH, 41, -0.3),))
    lat = int(h.read_var("LAT"))
    d = np.abs(np.diff(y, axis=1))
    before = np.max(d[:, 2 * lat:CH])
    assert np.max(d[:, CH:CH + 4 * lat]) <= 1.5 * before


@pytest.mark.parametrize("tau,sgn", [(0.5, 1), (-0.5, -1)])
def test_phase_mode_mid_exact_and_direction(tau, sgn):
    sr = 48000
    n = 2 * sr
    m = 0.5 * np.sin(2 * np.pi * 300 * np.arange(n) / sr)
    x = np.vstack([m, m])
    y, h = run(sr, x, {1: 0, 10: 0, 40: 1, 41: tau, 43: 1})
    lat = int(h.read_var("LAT"))
    assert mid_ok(y, x, lat)
    st = 3 * lat
    t = np.arange(n - st) / sr
    ph = []
    for ch in (0, 1):
        z = np.sum(y[ch, st:] * np.exp(-2j * np.pi * 300 * t))
        ph.append(np.degrees(np.angle(z)))
    lag = ((ph[1] - ph[0] + 180) % 360) - 180   # > 0: L lags R
    assert abs(lag - sgn * 90) <= 3


def test_phase_mode_mid_with_noise():
    sr = 48000
    x = mono(sr, 1.5)
    y, h = run(sr, x, {1: 1, 10: 1, 40: 1, 41: 0.5, 43: 1})
    assert mid_ok(y, x, int(h.read_var("LAT")))


def test_itd_respects_srate():
    _, h = run(44100, mono(44100, 1.0), {40: 1, 41: 0.5, 43: 0})
    assert h.read_var("lt_d") == 22
