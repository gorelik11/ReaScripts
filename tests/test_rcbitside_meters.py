import math

import pytest

from rcbitside_ysfx import mono, needs_ysfx, run

pytestmark = needs_ysfx


def meters(settings, sr=48000):
    _, h = run(sr, mono(sr, 2.0), settings)
    return {v: h.read_var(v) for v in ("m_sm_db", "m_stmono_db", "m_corr", "m_mono_exact",
                                       "m_comb_notch_hz", "m_comb_500_db")}


def test_width_meters():
    m = meters({1: 1, 2: -2.5})
    assert m["m_sm_db"] == pytest.approx(-15.05, abs=0.3)
    assert m["m_stmono_db"] == pytest.approx(0.134, abs=0.03)
    assert m["m_corr"] == pytest.approx((1 - 2 ** -5) / (1 + 2 ** -5), abs=0.01)
    assert m["m_mono_exact"] == 1


def test_phase_mode_is_mono_exact():
    assert meters({1: 0, 40: 1, 41: 0.5, 43: 1})["m_mono_exact"] == 1


def test_time_mode_comb_readout():
    m = meters({1: 0, 40: 1, 41: 0.7, 43: 0})
    assert m["m_mono_exact"] == 0
    assert m["m_comb_notch_hz"] == pytest.approx(714, abs=1)
    assert m["m_comb_500_db"] == pytest.approx(20 * math.log10(abs(math.cos(math.pi * 500 * 0.0007))), abs=0.01)
    assert m["m_comb_500_db"] == pytest.approx(-6.86, abs=0.01)


def test_neutral_meters_quiet():
    m = meters({1: 0})
    assert m["m_sm_db"] <= -100
    assert m["m_mono_exact"] == 1
