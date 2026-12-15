"""Dima 2026-12-15: Width Taps 1/2 (like NULL Spread: two unrelated delays give an irregular,
less tonal comb).  Tap 2 at D * 1.584 (17.9/11.3), weights 0.6/0.4 power-normalised so the
Width Level keeps its meaning.  Mid stays exact."""
import math

import numpy as np
import pytest

from rcbitside_ysfx import mid_ok, mono, needs_ysfx, run

pytestmark = needs_ysfx
SR = 48000
W1 = 0.6 / math.sqrt(0.52)
W2 = 0.4 / math.sqrt(0.52)


def noise(sec=2.0):
    n = np.random.default_rng(7).standard_normal(int(sec * SR)) * 0.1
    return np.vstack([n, n])


def test_one_tap_default_unchanged():
    x = mono(SR, 1.0)
    y0, _ = run(SR, x, {1: 1})
    y1, _ = run(SR, x, {1: 1, 7: 0})
    assert np.array_equal(y0, y1)


@pytest.mark.parametrize("dms", [15, 11.5, 40])
def test_two_taps_side_is_exact(dms):
    x = noise()
    y, h = run(SR, x, {1: 1, 2: -2.5, 3: dms, 7: 1})
    lat = int(h.read_var("LAT"))
    d1 = int(math.floor(dms * SR / 1000 + 0.5))
    d2 = int(math.floor(d1 * 1.584 + 0.5))
    m = x[0]
    n = np.arange(lat + d2 + 10, x.shape[1])
    ref = 2 ** -2.5 * (W1 * m[n - lat - d1] + W2 * m[n - lat - d2])
    s = (y[0, n] - y[1, n]) / 2
    assert np.max(np.abs(s - ref)) <= 1e-12
    assert mid_ok(y, x, lat)


def test_two_taps_keep_side_level():
    x = noise(3.0)
    _, h1 = run(SR, x, {1: 1, 7: 0})
    _, h2 = run(SR, x, {1: 1, 7: 1})
    assert h2.read_var("m_sm_db") == pytest.approx(h1.read_var("m_sm_db"), abs=0.3)


def test_taps_switch_is_ramped():
    x = noise()
    on = 47 * 512
    y0, h = run(SR, x, {1: 1, 7: 0})
    y1, _ = run(SR, x, {1: 1, 7: 0}, ((on, 7, 1),))
    d = np.abs(y1[0] - y0[0])
    assert d[:on].max() == 0
    assert d[on: on + 24].max() < 0.25 * d[on + 240: on + 4000].max()


@pytest.mark.parametrize("sr", [96000, 192000])
def test_two_taps_long_delay_high_rate(sr):
    x = mono(sr, 1.0)
    y, h = run(sr, x, {1: 1, 3: 40, 7: 1})
    assert np.all(np.isfinite(y))
    assert mid_ok(y, x, int(h.read_var("LAT")))
