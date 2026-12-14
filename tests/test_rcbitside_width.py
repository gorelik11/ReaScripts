import math

import numpy as np
import pytest

from rcbitside_ysfx import host_io, mid_ok, mono, needs_ysfx, run, stereo

pytestmark = needs_ysfx
CH = 48128            # = 94 * 512, a block boundary


def side(y):
    return (y[0] - y[1]) / 2


def D_of(sr, ms):
    return math.floor(ms * sr / 1000 + 0.5)


def R_of(sr):
    return math.floor(0.005 * sr + 0.5)


@pytest.mark.parametrize("sr", [44100, 48000, 96000])
def test_mid_is_original(sr):
    x = mono(sr, 1.0)
    y, h = run(sr, x, {1: 1})
    assert mid_ok(y, x, int(h.read_var("LAT")))


@pytest.mark.parametrize("sr,ms", [(48000, 15), (96000, 15), (44100, 5)])
def test_side_is_exact_delayed_copy(sr, ms):
    x = mono(sr, 1.0)
    y, h = run(sr, x, {1: 1, 2: -2.5, 3: ms})
    lat, D = int(h.read_var("LAT")), D_of(sr, ms)
    assert h.read_var("D") == D
    g = 2 ** h.read_var("slider2")
    s = side(y)[lat + D + R_of(sr):]
    ref = g * x[0, R_of(sr):x.shape[1] - lat - D]
    assert np.max(np.abs(s - ref)) <= 2 ** -50 * np.max(np.abs(x))


def test_d_44100_5ms():
    _, h = run(44100, mono(44100, 0.1), {1: 1, 3: 5})
    assert h.read_var("D") == 221


def test_polarity_mirrors():
    sr = 48000
    x = mono(sr, 1.0)
    a, _ = run(sr, x, {1: 1})
    b, _ = run(sr, x, {1: 1, 4: 1})
    st = 20000
    assert np.max(np.abs(side(a)[st:] + side(b)[st:])) <= 1e-15


def gain_track(sr, settings, changes):
    """Side / M[n-LAT-D]: the applied Width gain per output sample (mono input)."""
    x = mono(sr, 2.0)
    y, h = run(sr, x, settings, changes)
    lat, D = int(h.read_var("LAT")), int(h.read_var("D"))
    s = side(y)[lat + D:]
    m = x[0, :x.shape[1] - lat - D]
    return s / np.where(np.abs(m) > 1e-3, m, np.nan), lat + D, h


def test_polarity_flip_ramped():
    sr = 48000
    g, off, h = gain_track(sr, {1: 1}, ((CH, 4, 1),))
    R = R_of(sr)
    i0 = CH - off
    g0 = 2 ** -2.5
    seg = g[i0:i0 + R]
    expect = g0 + (-2 * g0) * (np.arange(1, R + 1) / R)
    ok = ~np.isnan(seg)
    assert np.max(np.abs(seg[ok] - expect[ok])) < 1e-9
    assert abs(np.nanmax(np.abs(g[i0 + R:])) - g0) < 1e-9


def test_level_grid_values():
    _, h = run(48000, mono(48000, 0.5), {1: 1, 2: -3.05})
    assert h.read_var("g_w") == 2 ** h.read_var("slider2")


def test_toggle_jump_ramped():
    sr = 48000
    g, off, _ = gain_track(sr, {1: 0}, ((CH, 1, 1),))
    R, i0, g0 = R_of(sr), CH - off, 2 ** -2.5
    assert np.nanmax(np.abs(g[:i0])) == 0
    seg = g[i0:i0 + R]
    expect = g0 * np.arange(1, R + 1) / R
    ok = ~np.isnan(seg)
    assert np.max(np.abs(seg[ok] - expect[ok])) < 1e-9
    after = g[i0 + R:]
    assert np.nanmax(np.abs(after - g0)) <= 1e-12   # a ratio of floats, not the gain itself


def test_stereo_input_side_passes():
    sr = 48000
    x = stereo(sr, 1.0)
    xi = host_io(x, sr)
    y, h = run(sr, x, {1: 0})
    lat = int(h.read_var("LAT"))
    assert np.array_equal(y[:, lat:], xi[:, :-lat])
    y, h = run(sr, x, {1: 1})
    D, g, R = int(h.read_var("D")), 2 ** -2.5, R_of(sr)
    m = (x[0] + x[1]) / 2
    sw = g * m[R:x.shape[1] - lat - D]
    assert np.max(np.abs((y[0, lat:] - xi[0, :-lat])[D + R:] - sw)) <= 1e-15
    assert np.max(np.abs((y[1, lat:] - xi[1, :-lat])[D + R:] + sw)) <= 1e-15


def test_delay_change_no_click():
    sr = 48000
    n = 2 * sr
    m = 0.5 * np.sin(2 * np.pi * 220 * np.arange(n) / sr)
    x = np.vstack([m, m])
    y, h = run(sr, x, {1: 1, 3: 15}, ((CH, 3, 20),))
    lat, R, g = int(h.read_var("LAT")), R_of(sr), 2 ** -2.5
    D0, D1 = D_of(sr, 15), D_of(sr, 20)
    s = side(y)
    idx = np.arange(CH, CH + R)
    t = (idx - CH + 1) / R
    ref = g * ((1 - t) * m[idx - lat - D0] + t * m[idx - lat - D1])
    assert np.max(np.abs(s[idx] - ref)) <= 1e-9
    after = np.arange(CH + R, n)
    assert np.max(np.abs(s[after] - g * m[after - lat - D1])) <= 1e-9
    before = np.arange(lat + D0, CH)
    assert np.max(np.abs(s[before] - g * m[before - lat - D0])) <= 1e-9


def band_db(sig, ref, sr, lo, hi):
    F = np.fft.rfftfreq(len(sig), 1 / sr)
    sel = (F >= lo) & (F < hi)
    a = np.sum(np.abs(np.fft.rfft(sig))[sel] ** 2)
    b = np.sum(np.abs(np.fft.rfft(ref))[sel] ** 2)
    return 10 * np.log10(a / b)


@pytest.mark.parametrize("typ", [0, 1])
@pytest.mark.parametrize("hp,fc", [(1, 150), (2, 300), (3, 500)])
def test_side_hp(typ, hp, fc):
    sr = 48000
    x = mono(sr, 3.0, seed=4)
    ref, h = run(sr, x, {1: 1})
    y, h = run(sr, x, {1: 1, 5: hp, 6: typ})
    lat = int(h.read_var("LAT"))
    assert mid_ok(y, x, lat)
    st = sr
    s, r = side(y)[st:], side(ref)[st:]
    assert band_db(s, r, sr, 10, fc / 2) <= (-24 if typ == 0 else -40)
    hi = 4 * fc if typ == 0 else 2 * fc
    assert abs(band_db(s, r, sr, hi, 20000)) <= 0.1


def test_hp_off_is_identical():
    sr = 48000
    x = mono(sr, 1.0)
    a, _ = run(sr, x, {1: 1})
    b, _ = run(sr, x, {1: 1, 5: 0, 6: 1})
    assert np.array_equal(a, b)


def test_hp_switch_crossfades():
    sr = 48000
    x = mono(sr, 2.0)
    y, h = run(sr, x, {1: 1}, ((CH, 5, 3),))
    s = side(y)
    d = np.abs(np.diff(s[CH - 200:CH + 2 * R_of(sr)]))
    d0 = np.max(np.abs(np.diff(s[CH - 20000:CH - 200])))
    assert np.max(d) <= 1.5 * d0


def test_switch_on_with_hp_has_history():
    """Width off with HP 300 selected, then on: the HP ring already holds history, so the Side
    ramps in at once (no silent gap of LAT, no step after it)."""
    sr = 48000
    x = mono(sr, 2.0)
    y, h = run(sr, x, {1: 0, 5: 2}, ((CH, 1, 1),))
    s = side(y)
    R = R_of(sr)
    assert np.max(np.abs(s[CH + R:CH + R + 2000])) > 0.01
    d = np.max(np.abs(np.diff(s[CH:])))
    d_ref = np.max(np.abs(np.diff(s[CH + 30000:])))
    assert d <= 1.5 * d_ref


@pytest.mark.parametrize("slider,before,after", [(1, 0, 1), (2, -2.5, -6), (4, 0, 1), (3, 15, 20)])
def test_width_follows_slider_without_at_slider(slider, before, after):
    """The GUI writes sliders with slider_automate; REAPER need not run @slider afterwards.
    A Width slider written WITHOUT request_slider must still reach the audio."""
    from rcbitside_ysfx import JsfxHost, PLUGIN
    sr = 48000
    x = mono(sr, 2.0)
    h = JsfxHost(str(PLUGIN), srate=sr, block=512)
    h.play()
    h.host_slider(1, 1 if slider != 1 else before)
    y = np.zeros_like(x)
    for s in range(0, x.shape[1], 512):
        if s == CH:
            h.set_slider(slider, after)          # no request_slider(): @slider does not run
        y[:, s:s + 512] = h.process(x[:, s:s + 512])
    lat = int(h.read_var("LAT"))
    D = D_of(sr, 20 if slider == 3 else 15)
    g = (-1 if slider == 4 else 1) * 2 ** (-6 if slider == 2 else -2.5)
    st = CH + 2 * R_of(sr) + 512
    assert np.max(np.abs(side(y)[st:] - g * x[0, st - lat - D:x.shape[1] - lat - D])) <= 1e-12
