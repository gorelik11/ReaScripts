"""Regression tests for the final-review findings (2026-12-14)."""
import sys
from pathlib import Path

import numpy as np
import pytest

from rcbitside_ysfx import JsfxHost, PLUGIN, mono, needs_ysfx, run

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import rcbitside_oracle as O  # noqa: E402

pytestmark = needs_ysfx
AIR = [(20, 90), (400, -90), (2000, 90), (6000, -90), (11000, 90)]


def side(y):
    return (y[0] - y[1]) / 2


def env_db(s, sr, f0, ref):
    win = int(round(sr / f0)) * 8
    e = np.array([np.sqrt(2 * np.mean(s[i:i + win] ** 2)) for i in range(0, len(s) - win, win)])
    return 20 * np.log10(np.min(e) / ref)


def sine(sr, f0, seconds, amp=0.5):
    m = amp * np.sin(2 * np.pi * f0 * np.arange(int(sr * seconds)) / sr)
    return np.vstack([m, m])


def run_blocks(sr, x, settings, changes, block):
    h = JsfxHost(str(PLUGIN), srate=sr, block=block)
    h.play()
    for n, v in settings.items():
        h.host_slider(n, v)
    pending = sorted(changes)
    y = np.zeros_like(x)
    for s in range(0, x.shape[1], block):
        while pending and pending[0][0] <= s:
            _, n, v = pending.pop(0)
            h.host_slider(n, v)
        y[:, s:s + block] = h.process(x[:, s:s + block], block=min(block, x.shape[1] - s))
    return y, h


def test_linear_hp_switch_has_no_gap():
    """Review I1: Causal -> Linear Side HP at D = 40 ms must not silence the Side."""
    sr = 48000
    x = sine(sr, 2000, 3.0)
    ch = 100 * 512
    y, h = run(sr, x, {1: 1, 3: 40, 5: 1, 6: 0}, ((ch, 6, 1),))
    lat = int(h.read_var("LAT"))
    s = side(y)
    assert env_db(s[ch:ch + 2 * sr], sr, 2000, 2 ** -2.5 * 0.5) >= -1.0


def test_linear_hp_convolver_goes_idle():
    """Review I2: after Linear HP is switched off (and Width off) the convolver stops."""
    sr = 48000
    x = mono(sr, 4.0)
    ffts = []
    y, h = run(sr, x, {1: 1, 5: 1, 6: 1}, ((sr // 512 * 512, 5, 0), (sr // 512 * 512, 1, 0)),
               probe=lambda h, s, e: ffts.append(h.read_var("n_fft")))
    assert ffts[-1] == ffts[len(ffts) // 2]


def test_freq_crossing_is_smooth():
    """Review I3: P2 400 -> 3000 Hz crosses P3 (2 kHz) on the ±90 Air map: a 4 kHz sine's Side
    must not dip more than a <= 20 deg/hop crossfade allows."""
    sr = 48000
    x = sine(sr, 4000, 4.0)
    st = {1: 0, 10: 1}
    for i, (f, a) in enumerate(AIR):
        st[21 + 2 * i], st[22 + 2 * i] = f, a
    ch = 188 * 512
    y, h = run(sr, x, st, ((ch, 23, 3000),))
    s = side(y)
    assert env_db(s[ch:ch + 2 * sr], sr, 4000, 2 ** -2.5 * 0.5) >= -0.15


@pytest.mark.parametrize("block", [512, 4096, 8192])
def test_motion_smooth_with_large_blocks(block):
    """Review I4: blocks longer than K must not make one kernel step larger than 20 deg."""
    sr = 48000
    x = sine(sr, 3000, 5.0)
    ch = 12 * 8192
    y, h = run_blocks(sr, x, {1: 0, 10: 1}, ((ch, 26, -90),), block)
    s = side(y)
    assert env_db(s[ch:ch + 3 * sr], sr, 3000, 2 ** -2.5 * 0.5) >= -0.15


def test_width_at_384k_has_no_pre_echo():
    """Review I5: at 384 kHz a 40 ms Width delay must not wrap the ring (Side before Mid)."""
    sr = 384000
    n = sr
    x = np.zeros((2, n))
    x[:, 1000] = 1.0
    y, h = run(sr, x, {1: 1, 3: 40})
    lat = int(h.read_var("LAT"))
    s = side(y)
    assert np.argmax(np.abs(y[0] + y[1])) == 1000 + lat
    assert np.argmax(np.abs(s)) > 1000 + lat
