"""Dima's live feedback 2026-12-14: mono check, balance meter, Phase-mode IPD readout,
REAPER's own slider panel hidden."""
import math

import numpy as np
import pytest

from rcbitside_ysfx import PLUGIN, mono, needs_ysfx, run

pytestmark = needs_ysfx


def test_mono_check_outputs_l_plus_r():
    sr = 48000
    x = mono(sr, 1.0)
    y, h = run(sr, x, {1: 1, 10: 1, 50: 1})
    lat = int(h.read_var("LAT"))
    assert np.array_equal(y[0], y[1])
    m = y[0, lat:]
    assert np.max(np.abs(m - x[0, :-lat])) <= 2 ** -50 * np.max(np.abs(x))


def test_meters_measure_stereo_even_with_mono_check():
    _, h = run(48000, mono(48000, 2.0), {1: 1, 2: -2.5, 50: 1})
    assert h.read_var("m_sm_db") == pytest.approx(-15.05, abs=0.3)


def test_balance_meter():
    sr = 48000
    x = mono(sr, 2.0)
    x[1] *= 0.5                                   # R 6 dB down
    _, h = run(sr, x, {1: 0})
    assert h.read_var("m_bal_db") == pytest.approx(20 * math.log10(2), abs=0.1)  # + = L louder
    # white noise through Width: the comb's lean averages out (a tone would really lean)
    n = np.random.default_rng(3).standard_normal(2 * sr) * 0.1
    _, h = run(sr, np.vstack([n, n]), {1: 1})
    assert abs(h.read_var("m_bal_db")) <= 0.2


@pytest.mark.parametrize("tau", [0.37, -0.5, 0.7])
def test_phase_mode_ipd_readout(tau):
    _, h = run(48000, mono(48000, 0.2), {40: 1, 41: tau, 43: 1})
    a = min(1, math.tan(math.pi * 500 * abs(tau) / 1000))
    assert h.read_var("m_ipd_deg") == pytest.approx(math.copysign(2 * math.degrees(math.atan(a)), tau), abs=0.01)


def test_reaper_slider_panel_hidden():
    for line in PLUGIN.read_text().splitlines():
        if line.startswith("slider") and ":" in line and ">" in line:
            assert line.split(">", 1)[1].startswith("-"), line
