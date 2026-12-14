import numpy as np
import pytest

from rcbitside_ysfx import JsfxHost, PLUGIN, host_io, k_for, needs_ysfx, run, stereo

pytestmark = needs_ysfx

DEFAULTS = {1: 1, 2: -2.5, 3: 15, 4: 0, 5: 0, 6: 0, 10: 0, 11: -2.5, 12: 0,
            21: 20, 22: 25, 23: 400, 24: 60, 25: 2000, 26: 120, 27: 6000, 28: 160,
            29: 11000, 30: 180, 40: 0, 41: 0, 42: 1000, 43: 0}


def test_desc_line():
    assert PLUGIN.read_text().splitlines()[0] == \
        "desc:RCBitSide V1.0 - Mono-safe Side: Width, Panorama, Low ITD"


def test_compiles_and_has_slider_map():
    h = JsfxHost(str(PLUGIN), srate=48000)
    for n, v in DEFAULTS.items():
        assert h.read_var(f"slider{n}") == v, n


@pytest.mark.parametrize("sr", [44100, 48000, 96000, 192000])
def test_latency_constant_without_playback(sr):
    h = JsfxHost(str(PLUGIN), srate=sr)
    K = k_for(sr)
    assert h.read_var("K") == K
    assert h.read_var("LAT") == 2.5 * K
    assert h.pdc_delay() == 2.5 * K


@pytest.mark.parametrize("sr", [48000, 96000])
def test_all_parts_off_is_delayed_identity(sr):
    x = stereo(sr, 1.0)
    y, h = run(sr, x, {1: 0, 10: 0, 40: 0})
    lat = int(h.read_var("LAT"))
    assert np.array_equal(y[:, lat:], host_io(x, sr)[:, :-lat])
    assert np.all(y[:, :lat] == 0)
