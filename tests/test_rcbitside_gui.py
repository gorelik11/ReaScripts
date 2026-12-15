"""RCBitSide @gfx: drawing, point drag, header checkboxes, presets, wheel.

Threading rule under test: @gfx writes only sliders (slider_automate) and GUI-owned state;
engine memory and variables change only when audio is processed."""
import math

import numpy as np
import pytest

import rcbitside_ysfx as R
from rcbitside_ysfx import PLUGIN, engine_phase, motion_hops, needs_ysfx, wrap180

import sys as _sys
from pathlib import Path as _Path
_sys.path.insert(0, str(_Path(__file__).resolve().parent.parent / 'tools'))
import rcbitside_oracle as O  # noqa: E402

pytestmark = needs_ysfx

SR = 48000
BLOCK = 512
FREQS = [20, 400, 2000, 6000, 11000]
CHATGPT = [25, 60, 120, 160, 180]
AIR = [90, -90, 90, -90, 90]
KERN = (15 * 32768, 3 * 32768)            # family 0 (pan) kernel slots


def host(w=900, h=560):
    hst = R.JsfxHost(str(PLUGIN), srate=SR, block=BLOCK)
    hst.play()
    hst.gfx_open(w, h)
    return hst


def var(h, name):
    return h.read_var(name)


def blocks(h, n, seed=3):
    rng = np.random.default_rng(seed)
    for _ in range(n):
        m = rng.standard_normal(BLOCK) * 0.1
        h.process(np.vstack([m, m]))


def arc_xy(h, ang):
    cx, cy, r = var(h, "gui_arc_cx"), var(h, "gui_arc_cy"), var(h, "gui_arc_r")
    a = math.radians(ang)
    return cx - r * math.cos(a), cy - r * math.sin(a)


def astep(a, b):
    r = b - a
    return r if abs(r) <= 180 else r - 360 * math.copysign(1, r)


@pytest.mark.parametrize("size", [(900, 560), (600, 400), (1400, 900), (420, 300)])
def test_gfx_draws(size):
    h = host(*size)
    for x, y in ((-1, -1), (size[0] // 2, size[1] // 2), (10, 10)):
        h.gfx_frame(x, y)
    assert var(h, "gui_frames") >= 3
    px = np.frombuffer(h._pixels, dtype=np.uint8)
    assert px.any()
    assert not [m for m in h._msgs if "error" in m.lower()]
    # every point is inside the window
    for i in range(1, 6):
        assert 0 <= var(h, f"gui_px{i}") < size[0]
        assert 0 <= var(h, f"gui_py{i}") < size[1]


def test_drag_point_moves_sound():
    h = host()
    blocks(h, 1)
    h.gfx_frame(-1, -1)
    h.automations()                                   # clear
    px, py = var(h, "gui_px3"), var(h, "gui_py3")
    ex, ey = arc_xy(h, 120)
    assert abs(px - ex) <= 1 and abs(py - ey) <= 1
    kern0 = h.read_mem(*KERN)
    pe0, kg0 = engine_phase(h), var(h, "kern_gen")

    h.gfx_frame(px, py, 0)
    h.gfx_frame(px, py, 1)
    assert h.read_var("slider26") == 120              # a press alone changes nothing
    for a in (116, 110, 104, 98, 93, 90):
        x, y = arc_xy(h, a)
        h.gfx_frame(round(x), round(y), 1)
        assert abs(h.read_var("slider26") - a) <= 1, a
        assert h.read_var("slider26") == round(h.read_var("slider26"))
        # @gfx never touches the engine
        assert np.array_equal(h.read_mem(*KERN), kern0)
        assert np.array_equal(engine_phase(h), pe0) and var(h, "kern_gen") == kg0
    h.gfx_frame(round(x), round(y), 0)
    assert abs(h.read_var("slider26") - 90) <= 2
    assert 26 in h.automations()
    target = h.read_var("slider26")

    # the engine follows per bin, <= 20 deg per step, and ends on the target curve
    seen = [engine_phase(h)]
    for _ in range(4 * 12):                           # 12 hops of K = 2048
        blocks(h, 1)
        seen.append(engine_phase(h))
    steps = [np.max(np.abs(wrap180(b - a))) for a, b in zip(seen, seen[1:])]
    assert max(steps) <= 20 + 1e-9
    pts = list(zip(FREQS, CHATGPT)); pts[2] = (FREQS[2], target)
    K = int(h.read_var("K"))
    f = np.arange(K // 2 + 1) * 48000 / K
    assert np.max(np.abs(wrap180(seen[-1] - O.phase_curve(f, pts, "zones", 48000, K)))) <= 1e-9
    assert var(h, "kern_gen") > kg0


@pytest.mark.parametrize("n,name", [(1, "gui_cb1"), (10, "gui_cb10"), (40, "gui_cb40")])
def test_section_checkbox_toggles(n, name):
    h = host()
    x, y = var(h, name + "_x"), var(h, name + "_y")
    v0 = h.read_var(f"slider{n}")
    h.automations()
    h.click(x, y)
    assert h.read_var(f"slider{n}") == 1 - v0
    assert n in h.automations()
    h.click(x, y)
    assert h.read_var(f"slider{n}") == v0


# Presets menu: (name shown, curve 0 Zones / 1 Smooth, angles); frequencies always FREQS
PRESETS = [
    ("Front", 1, [90, 80, 100, 85, 95]),
    ("Overhead", 0, [90, -90, 90, -90, 90]),
    ("Left 45\u00b0", 1, [90, 75, 55, 40, 35]),
    ("Right 45\u00b0", 1, [90, 105, 125, 140, 145]),
    ("Left ear", 1, [80, 55, 25, 10, 5]),
    ("Right ear", 1, [100, 125, 155, 170, 175]),
    ("Stage spread", 0, [90, 60, 120, 40, 140]),
    ("ChatGPT map", 0, [25, 60, 120, 160, 180]),
]


def pick(h, n):
    """Open the Presets menu and choose preset n (1-based).  Menu item 1 is the greyed hint
    line; separators do not count (REAPER gfx_showmenu numbering), so preset n = item n+1."""
    h.menu_answer = n + 1
    h.click(var(h, "gui_pre_x"), var(h, "gui_pre_y"))


def test_preset_button():
    h = host()
    blocks(h, 1)
    h.gfx_frame(-1, -1)
    h.automations()
    kg0 = var(h, "kern_gen")
    old = [h.read_var(f"slider{22 + 2 * i}") for i in range(5)]
    pick(h, 2)                                        # Overhead (±90 Air)
    for i in range(5):
        assert h.read_var(f"slider{21 + 2 * i}") == FREQS[i]
        assert h.read_var(f"slider{22 + 2 * i}") == AIR[i]
    assert h.read_var("slider12") == 0
    auto = h.automations()
    assert set(range(21, 31)) | {12} <= auto
    # per-bin rule: generations = ceil(max per-bin phase change / 20)
    hops = motion_hops(48000, list(zip(FREQS, old)), list(zip(FREQS, AIR)))
    blocks(h, 4 * (hops + 4))
    assert var(h, "kern_gen") - kg0 == hops

    pick(h, 8)                                        # ChatGPT map
    for i in range(5):
        assert h.read_var(f"slider{21 + 2 * i}") == FREQS[i]
        assert h.read_var(f"slider{22 + 2 * i}") == CHATGPT[i]


def test_wheel_changes_freq():
    h = host()
    x, y = var(h, "gui_px2"), var(h, "gui_py2")
    h.automations()
    h.gfx_frame(x, y, 0, wheel=1.0)
    f = h.read_var("slider23")
    assert f == round(400 * 2 ** (1 / 12))
    assert 23 in h.automations()
    h.gfx_frame(x, y, 0, wheel=-1.0)
    h.gfx_frame(x, y, 0, wheel=-1.0)
    assert h.read_var("slider23") == round(f * 2 ** (-2 / 12))
    assert h.read_var("slider24") == 60


def test_slider_widget_on_grid():
    """Width level drag lands exactly on the 0.05-bit grid."""
    h = host()
    x0, x1, y = var(h, "gui_lvl_x0"), var(h, "gui_lvl_x1"), var(h, "gui_lvl_y")
    h.gfx_frame(x0 + 3, y, 0)
    h.gfx_frame(x0 + 3, y, 1)
    for x in np.linspace(x0 + 3, x0 + 0.37 * (x1 - x0), 7):
        h.gfx_frame(round(x), y, 1)
        v = h.read_var("slider2")
        assert v == round(v * 20) / 20 and -12 <= v <= 0
    h.gfx_frame(round(x), y, 0)
    assert 2 in h.automations()


def test_rpl_presets():
    """RCBitSide V1.0.rpl, read by ysfx's own REAPER preset-library parser."""
    import ctypes as C
    from tools.curve_probe import host as H
    L = H._L()
    L.ysfx_load_bank.argtypes, L.ysfx_load_bank.restype = [C.c_char_p], C.c_void_p
    L.ysfx_bank_free.argtypes = [C.c_void_p]

    class Preset(C.Structure):
        _fields_ = [("name", C.c_char_p), ("blob_name", C.c_char_p), ("state", C.POINTER(H._State))]

    class Bank(C.Structure):
        _fields_ = [("name", C.c_char_p), ("presets", C.POINTER(Preset)), ("preset_count", C.c_uint32)]

    rpl = PLUGIN.parent / (PLUGIN.name + ".rpl")
    p = L.ysfx_load_bank(str(rpl).encode())
    assert p
    try:
        b = C.cast(p, C.POINTER(Bank)).contents
        got = {}
        for k in range(b.preset_count):
            pr = b.presets[k]
            st = pr.state.contents
            got[pr.name.decode()] = {st.sliders[i].index + 1: st.sliders[i].value
                                     for i in range(st.slider_count)}
    finally:
        L.ysfx_bank_free(p)
    # the same Panorama maps as the GUI's Presets menu (Overhead is named ±90 Air there)
    want = {("±90 Air" if n == "Overhead" else n): (c, a) for n, c, a in PRESETS}
    assert set(got) == set(want)
    for name, (curve, angles) in want.items():
        s = got[name]
        assert s[10] == 1 and s[12] == curve and s[1] == 1 and s[2] == -2.5 and s[40] == 0
        for i in range(5):
            assert s[21 + 2 * i] == FREQS[i] and s[22 + 2 * i] == angles[i]


@pytest.mark.parametrize("curve", [0, 1])
@pytest.mark.parametrize("angles", [CHATGPT, AIR, [-170, 100, 30, -45, 170]])
def test_gui_curve_matches_oracle(curve, angles):
    """The φ(f) preview (GUI's own copy of the curve maths) equals the oracle's curve."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import rcbitside_oracle as O
    h = R.JsfxHost(str(PLUGIN), srate=SR, block=BLOCK)
    freqs = [6000, 20, 2000, 400, 11000]                  # unsorted on purpose
    for i in range(5):
        h.host_slider(21 + 2 * i, freqs[i])
        h.host_slider(22 + 2 * i, angles[i])
    h.host_slider(12, curve)
    h.gfx_open(900, 560)
    n = int(var(h, "gui_cn"))
    got = h.read_mem(int(var(h, "gui_cv")), n)
    f = 20 * 1000 ** (np.arange(n) / (n - 1))
    ref = O.phase_curve(f, list(zip(freqs, angles)), "zones" if curve == 0 else "smooth",
                        SR, R.k_for(SR))
    ref = ref - 360 * np.ceil((ref - 180) / 360)
    d = np.abs(got - ref)
    d = np.minimum(d, 360 - d)
    assert d.max() < 1e-6


# ---- balance / correlation meter, Mono button, Phase IPD readout, full reachability

def _feed(h, n, gl=1.0, gr=1.0, seed=5):
    rng = np.random.default_rng(seed)
    for _ in range(n):
        m = rng.standard_normal(BLOCK) * 0.1
        h.process(np.vstack([gl * m, gr * m]))


def _parts_off(h):
    for n in (1, 10, 40):
        h.host_slider(n, 0)


def test_mono_button_toggles_slider50():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    x, y = var(h, "gui_mono_x"), var(h, "gui_mono_y")
    assert h.read_var("slider50") == 0
    h.click(x, y)
    assert h.read_var("slider50") == 1
    assert 50 in h.automations()
    h.click(x, y)
    assert h.read_var("slider50") == 0
    assert 50 in h.automations()


def test_balance_marker_centred_for_mono():
    h = host()
    _parts_off(h)
    _feed(h, 30)
    h.gfx_frame(-1, -1)
    assert abs(var(h, "m_bal_db")) < 1e-9
    assert abs(var(h, "gui_bal_mx") - var(h, "gui_bal_cx")) < 0.01
    assert var(h, "m_corr") > 0.999


def test_balance_marker_left_for_l_louder():
    h = host()
    _parts_off(h)
    _feed(h, 30, gl=10 ** (1.5 / 20), gr=1.0)            # L +1.5 dB
    h.gfx_frame(-1, -1)
    assert abs(var(h, "m_bal_db") - 1.5) < 0.01
    cx, mx = var(h, "gui_bal_cx"), var(h, "gui_bal_mx")
    assert mx < cx - 10
    # R louder -> right
    h2 = host()
    _parts_off(h2)
    _feed(h2, 30, gl=1.0, gr=10 ** (2 / 20))
    h2.gfx_frame(-1, -1)
    assert var(h2, "gui_bal_mx") > var(h2, "gui_bal_cx") + 10
    # same scale both ways: 2 dB is further from centre than 1.5 dB
    assert var(h2, "gui_bal_mx") - var(h2, "gui_bal_cx") > cx - mx


def test_phase_mode_shows_ipd():
    h = host()
    for n, v in ((40, 1), (41, 0.35), (43, 1)):
        h.host_slider(n, v)
    _feed(h, 2)
    h.gfx_frame(-1, -1)
    ipd = var(h, "m_ipd_deg")
    exp = 2 * math.degrees(math.atan(min(1, math.tan(math.pi * 500 * 0.35 / 1000))))
    assert abs(ipd - exp) < 1e-6
    assert var(h, "gui_ipd_on") == 1
    assert var(h, "gui_ipd_shown") == ipd
    h.host_slider(41, -0.35)
    _feed(h, 1)
    h.gfx_frame(-1, -1)
    assert var(h, "gui_ipd_shown") < 0
    h.host_slider(43, 0)                                 # Time mode: ms, no IPD
    _feed(h, 1)
    h.gfx_frame(-1, -1)
    assert var(h, "gui_ipd_on") == 0


def test_points_list_drag():
    """P1..P5 frequency and angle can be dragged in the Points list (vertical drag)."""
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    x, y, dy = var(h, "gui_pl_fx"), var(h, "gui_pl_y"), var(h, "gui_pl_dy")
    y1 = y + dy                                          # P2 row
    h.gfx_frame(x, y1, 0); h.gfx_frame(x, y1, 1)
    for k in range(1, 8):
        h.gfx_frame(x, y1 - 6 * k, 1)
    h.gfx_frame(x, y1 - 42, 0)
    f = h.read_var("slider23")
    assert f > 400 and f == round(f) and 23 in h.automations()
    ax = var(h, "gui_pl_ax")
    h.gfx_frame(ax, y1, 0); h.gfx_frame(ax, y1, 1)
    h.gfx_frame(ax, y1 + 20, 1); h.gfx_frame(ax, y1 + 20, 0)
    a = h.read_var("slider24")
    assert a < 60 and a == round(a) and 24 in h.automations()
    assert h.read_var("slider23") == f


def test_every_parameter_has_a_gui_writer():
    """REAPER's slider panel is hidden: every slider must be written somewhere in @gfx."""
    src = PLUGIN.read_text(encoding="utf-8")
    gfx = src[src.index("@gfx"):]
    nums = [int(l.split(":")[0][6:]) for l in src.splitlines() if l.startswith("slider") and ":" in l
            and l.split(":")[0][6:].isdigit()]
    assert 50 in nums
    for n in nums:
        if n == 68:                                   # view setting: written without automation
            assert "slider68 = 1; sliderchange(slider68)" in gfx
            continue
        assert f"slider{n} = v; slider_automate(slider{n})" in gfx, n


# ---- Panorama Center and Shelf (slider13, slider60..66)

def _hs_drag(h, x0, x1, y, frac):
    """Press on the track's left end, drag to `frac` of its width, release."""
    h.gfx_frame(x0 + 1, y, 0); h.gfx_frame(x0 + 1, y, 1)
    x = round(x0 + frac * (x1 - x0))
    h.gfx_frame(x, y, 1); h.gfx_frame(x, y, 0)


def test_center_slider_writes_slider13():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    _hs_drag(h, var(h, "gui_cen_x0"), var(h, "gui_cen_x1"), var(h, "gui_cen_y"), 0.25)
    v = h.read_var("slider13")
    assert abs(v - 25) <= 1 and v == round(v)
    assert 13 in h.automations()


def test_shelf_checkbox_and_placement():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    h.click(var(h, "gui_cb60_x"), var(h, "gui_cb60_y"))
    assert h.read_var("slider60") == 1 and 60 in h.automations()
    for val in (1, 2, 0):
        h.click(var(h, f"gui_pl{val}_x"), var(h, f"gui_pl{val}_y"))
        assert h.read_var("slider61") == val
    assert 61 in h.automations()


def test_shelf_freq_slider_is_log():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    _hs_drag(h, var(h, "gui_shf_x0"), var(h, "gui_shf_x1"), var(h, "gui_shf_y"), 0.5)
    f = h.read_var("slider62")
    assert f == round(f) and abs(math.log(f / math.sqrt(500 * 16000))) < 0.05
    assert 62 in h.automations()
    x, y = var(h, "gui_shf_x0"), var(h, "gui_shf_y")
    h.gfx_frame(x + 20, y, 0, wheel=1.0)                   # wheel: 1/12 octave up
    assert h.read_var("slider62") == round(f * 2 ** (1 / 12))


@pytest.mark.parametrize("n,frac,lo,hi", [(63, 0.5, 0.1, 2), (64, 0.75, -4, 4),
                                          (65, 0.25, -100, 100), (66, 0.5, 0, 3)])
def test_shelf_linear_sliders(n, frac, lo, hi):
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    _hs_drag(h, var(h, f"gui_s{n}_x0"), var(h, f"gui_s{n}_x1"), var(h, f"gui_s{n}_y"), frac)
    v = h.read_var(f"slider{n}")
    assert abs(v - (lo + frac * (hi - lo))) <= 0.02 * (hi - lo)
    assert n in h.automations()


@pytest.mark.parametrize("pl,macro,micro,ratio", [(0, -2, 0, 0.5), (1, 0, 50, 1), (2, 1, 0, 1), (1, 2, -25, 2)])
def test_shelf_gain_readout(pl, macro, micro, ratio):
    h = host()
    for n, v in ((60, 1), (61, pl), (64, macro), (65, micro), (66, ratio)):
        h.host_slider(n, v)
    h.gfx_open(900, 560)
    bits = (macro + micro / 100) * ratio
    assert abs(var(h, "gui_sh_bits") - bits) < 1e-12
    assert abs(var(h, "gui_sh_db") - 20 * math.log10(2 ** bits)) < 1e-9
    far = 2 - 2 ** bits
    if pl == 0:
        assert var(h, "gui_sh_far_show") == 0
    else:
        assert var(h, "gui_sh_far_show") == 1
        assert var(h, "gui_sh_far_ok") == (1 if far > 0 else 0)
        if far > 0:
            assert abs(var(h, "gui_sh_far_db") - 20 * math.log10(far)) < 1e-9


def _amp(y, f, sec):
    n = np.arange(y.shape[0]) / SR
    A = np.vstack([np.sin(2 * np.pi * f * n), np.cos(2 * np.pi * f * n)]).T
    c, *_ = np.linalg.lstsq(A[-int(sec * SR):], y[-int(sec * SR):], rcond=None)
    return math.hypot(*c)


@pytest.mark.parametrize("pl,mirror", [(0, 1), (1, 1), (1, 0), (2, 0)])
def test_shelf_curve_matches_plugin(pl, mirror):
    """The GUI's shelf curve (near and far, dB) equals the plugin's measured response."""
    settings = {1: 0, 60: 1, 61: pl, 62: 2500, 63: 0.9, 64: -2 if pl == 0 else 0,
                65: 0 if pl == 0 else 50, 66: 0.5 if pl == 0 else 1, 67: mirror}
    g = R.JsfxHost(str(PLUGIN), srate=SR, block=BLOCK)
    for n, v in settings.items():
        g.host_slider(n, v)
    g.gfx_open(900, 560)
    n = int(var(g, "gui_shn_n"))
    near = g.read_mem(int(var(g, "gui_shn")), n)
    far = g.read_mem(int(var(g, "gui_shfr")), n)
    for i in (int(n * 0.3), int(n * 0.6), int(n * 0.75), int(n * 0.9)):
        f = 20 * 1000 ** (i / (n - 1))
        t = np.arange(int(1.5 * SR)) / SR
        x = 0.3 * np.sin(2 * np.pi * f * t)
        inp = np.vstack([x, -x]) if pl == 0 else np.vstack([x, x])
        y, _ = R.run(SR, inp, settings)
        if pl == 0:
            assert abs(20 * math.log10(_amp((y[0] - y[1]) / 2, f, 0.5) / 0.3) - near[i]) < 0.02, f
        else:
            yn, yo = (y[0], y[1]) if pl == 1 else (y[1], y[0])
            assert abs(20 * math.log10(_amp(yn, f, 0.5) / 0.3) - near[i]) < 0.02, f
            assert abs(20 * math.log10(_amp(yo, f, 0.5) / 0.3) - far[i]) < 0.02, f
    if mirror == 0:
        assert np.all(far == 0)


def test_shelf_mirror_toggle():
    h = host()
    h.host_slider(60, 1)
    h.gfx_frame(-1, -1)
    h.automations()
    x, y = var(h, "gui_mir_x"), var(h, "gui_mir_y")
    h.click(x, y)                                        # Side placement: disabled
    assert h.read_var("slider67") == 1 and 67 not in h.automations()
    h.click(var(h, "gui_pl1_x"), var(h, "gui_pl1_y"))
    h.click(x, y)
    assert h.read_var("slider67") == 0 and 67 in h.automations()
    h.click(x, y)
    assert h.read_var("slider67") == 1


@pytest.mark.parametrize("size", [(900, 700), (600, 400)])
def test_shelf_mirror_off_readout(size):
    h = host(*size)
    for n, v in ((60, 1), (61, 2), (64, 1), (66, 1), (67, 0)):
        h.host_slider(n, v)
    h.gfx_frame(-1, -1); h.gfx_frame(-1, -1)
    assert var(h, "gui_sh_far_show") == 1 and var(h, "gui_sh_far_ok") == 1
    assert var(h, "gui_sh_far_db") == 0
    n = int(var(h, "gui_shn_n"))
    assert np.all(h.read_mem(int(var(h, "gui_shfr")), n) == 0)
    assert not [m for m in h._msgs if "error" in m.lower()]


# ---- Max tilt (slider14) and the L/R response view of the phi(f) plot

def test_max_tilt_slider_and_alt_reset():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    x0, x1, y = var(h, "gui_mt_x0"), var(h, "gui_mt_x1"), var(h, "gui_mt_y")
    _hs_drag(h, x0, x1, y, 0.25)
    v = h.read_var("slider14")
    assert abs(v - 3) <= 0.2 and v == round(v * 10) / 10
    assert 14 in h.automations()
    xk = round(x0 + 0.25 * (x1 - x0))
    h.gfx_frame(xk, y, 0, mods=4); h.gfx_frame(xk, y, 1, mods=4); h.gfx_frame(xk, y, 0)
    assert h.read_var("slider14") == 0
    assert 14 in h.automations()


def test_lr_view_toggle_is_gui_only():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    assert var(h, "gui_plv") == 0
    h.click(var(h, "gui_plv1_x"), var(h, "gui_plv1_y"))
    assert var(h, "gui_plv") == 1
    h.click(var(h, "gui_plv0_x"), var(h, "gui_plv0_y"))
    assert var(h, "gui_plv") == 0
    assert h.automations() == set()                  # a view setting, not automation


def test_lr_view_survives_play_restart():
    """Dima 2026-12-15: L/R view fell back to phi(f) on the next playback: REAPER re-runs
    @init on play start and clears plain variables.  The view lives in hidden slider68."""
    import ctypes
    h = host()
    h.gfx_frame(-1, -1)
    h.click(var(h, "gui_plv1_x"), var(h, "gui_plv1_y"))
    assert h.read_var("slider68") == 1
    R_lib = h.__class__.__module__
    import sys
    sys.modules[R_lib]._L().ysfx_init(h._fx)          # what REAPER does on play start
    h.gfx_frame(-1, -1)
    assert var(h, "gui_plv") == 1


def _lr_ref(freqs, angles, level, center, tilt, curve=0):
    ph = O.phase_curve(freqs, list(zip(FREQS, angles)), "zones" if curve == 0 else "smooth",
                       SR, R.k_for(SR))
    g = 2.0 ** level
    x = center / 100 * np.cos(np.radians(ph))
    b = g * np.sin(np.radians(ph))
    a = g * x
    if tilt > 0:
        lim = O.tilt_limit(a, b, tilt)
        a = np.clip(a, -lim, lim)
    fl = 1e-16                                            # the GUI's floor (-160 dB)
    return (10 * np.log10(np.maximum((1 + a) ** 2 + b ** 2, fl)),
            10 * np.log10(np.maximum((1 - a) ** 2 + b ** 2, fl)))


@pytest.mark.parametrize("level,center,tilt", [(0, 100, 0), (-2.5, 60, 0), (0, 100, 3), (-1, 100, 1.5)])
@pytest.mark.parametrize("size", [(900, 700), (600, 400)])
def test_lr_curves_match_formula(level, center, tilt, size):
    h = R.JsfxHost(str(PLUGIN), srate=SR, block=BLOCK)
    for n, v in ((11, level), (13, center), (14, tilt), (10, 1)):
        h.host_slider(n, v)
    h.gfx_open(*size)
    h.click(var(h, "gui_plv1_x"), var(h, "gui_plv1_y"))
    h.gfx_frame(-1, -1)
    n = int(var(h, "gui_cn"))
    gl = h.read_mem(int(var(h, "gui_lrl")), n)
    gr = h.read_mem(int(var(h, "gui_lrr")), n)
    f = 20 * 1000 ** (np.arange(n) / (n - 1))
    rl, rr = _lr_ref(f, CHATGPT, level, center, tilt)
    assert np.max(np.abs(gl - rl)) < 1e-6 and np.max(np.abs(gr - rr)) < 1e-6
    if tilt > 0:
        assert np.max(np.abs(gl - gr)) <= tilt + 1e-9
    assert not [m for m in h._msgs if "error" in m.lower()]


# ---- Panorama Compensation (slider15): Center + Max tilt on/off, values kept

def test_compensation_checkbox_toggles():
    h = host()
    h.gfx_frame(-1, -1)
    h.automations()
    x, y = var(h, "gui_cmpcb_x"), var(h, "gui_cmpcb_y")
    assert h.read_var("slider15") == 1
    h.click(x, y)
    assert h.read_var("slider15") == 0 and 15 in h.automations()
    h.click(x, y)
    assert h.read_var("slider15") == 1 and 15 in h.automations()


def _lr_arrays(settings, size):
    h = R.JsfxHost(str(PLUGIN), srate=SR, block=BLOCK)
    for n, v in settings.items():
        h.host_slider(n, v)
    h.gfx_open(*size)
    h.click(var(h, "gui_plv1_x"), var(h, "gui_plv1_y"))
    h.gfx_frame(-1, -1)
    n = int(var(h, "gui_cn"))
    assert not [m for m in h._msgs if "error" in m.lower()]
    return h.read_mem(int(var(h, "gui_lrl")), n), h.read_mem(int(var(h, "gui_lrr")), n), h


@pytest.mark.parametrize("size", [(900, 700), (600, 400)])
def test_compensation_off_curves_are_uncompensated(size):
    base = {10: 1, 11: -1}
    l0, r0, _ = _lr_arrays({**base, 13: 100, 14: 0, 15: 1}, size)
    l1, r1, h = _lr_arrays({**base, 13: 40, 14: 2.5, 15: 0}, size)
    assert np.array_equal(l0, l1) and np.array_equal(r0, r1)
    assert h.read_var("slider13") == 40 and h.read_var("slider14") == 2.5   # values kept
    assert var(h, "gui_eff_tilt") == 0
    l2, r2, h = _lr_arrays({**base, 13: 40, 14: 2.5, 15: 1}, size)
    assert not np.array_equal(l0, l2)
    assert var(h, "gui_eff_tilt") == 2.5


@pytest.mark.parametrize("size", [(900, 716), (900, 700), (600, 400)])
def test_compensation_frame_separate_from_level(size):
    h = host(*size)
    h.gfx_frame(-1, -1)
    fx, fy, fw, fh = (var(h, "gui_cmp_" + k) for k in "xywh")
    assert fw > 0 and fh > 0
    # Panorama Level (the Side amount) lies entirely left of the frame
    assert var(h, "gui_plev_x1") + 6 < fx
    # Center and Max tilt inside it
    for k in ("cen", "mt"):
        assert fx < var(h, f"gui_{k}_x0") < var(h, f"gui_{k}_x1") < fx + fw
        assert fy < var(h, f"gui_{k}_y") < fy + fh
    # the title checkbox sits on the frame's top edge
    cx, cy = var(h, "gui_cmpcb_x"), var(h, "gui_cmpcb_y")
    assert fx < cx < fx + fw and abs(cy - fy) <= 8 * min(size[0] / 900, size[1] / 716) + 1
    # the frame stays above the Shelf panel and inside the window
    assert fy + fh < var(h, "gui_cb60_y") and fy + fh <= size[1]
    assert not [m for m in h._msgs if "error" in m.lower()]


# ---- Panorama Low Cut (slider16): LR4 magnitude G(f) on the Panorama Side

def test_low_cut_buttons():
    h = host(900, 740)
    h.gfx_frame(-1, -1)
    h.automations()
    for val in (2, 1, 3, 0):
        h.click(var(h, f"gui_lc{val}_x"), var(h, f"gui_lc{val}_y"))
        assert h.read_var("slider16") == val
    assert 16 in h.automations()
    # Low cut belongs to the Side amount (Level), not to the Compensation frame
    assert var(h, "gui_lc3_x") < var(h, "gui_cmp_x")


@pytest.mark.parametrize("lc,level,center,tilt", [(1, 0, 100, 0), (2, -1, 70, 3), (3, 0, 100, 1.5), (2, 0, 100, 3)])
@pytest.mark.parametrize("size", [(900, 740), (900, 716), (600, 400)])
def test_lr_curves_with_low_cut(lc, level, center, tilt, size):
    fc = (0, 150, 300, 500)[lc]
    gl, gr, h = _lr_arrays({10: 1, 11: level, 13: center, 14: tilt, 15: 1, 16: lc}, size)
    n = gl.size
    f = 20 * 1000 ** (np.arange(n) / (n - 1))
    ph = O.phase_curve(f, list(zip(FREQS, CHATGPT)), "zones", SR, R.k_for(SR))
    r4 = (f / fc) ** 4
    G = r4 / (1 + r4)
    gg = 2.0 ** level * G
    a = gg * center / 100 * np.cos(np.radians(ph))
    b = gg * np.sin(np.radians(ph))
    if tilt > 0:
        lim = O.tilt_limit(a, b, tilt)
        a = np.clip(a, -lim, lim)
    rl = 10 * np.log10(np.maximum((1 + a) ** 2 + b ** 2, 1e-16))
    rr = 10 * np.log10(np.maximum((1 - a) ** 2 + b ** 2, 1e-16))
    assert np.max(np.abs(gl - rl)) < 1e-6 and np.max(np.abs(gr - rr)) < 1e-6
    if tilt > 0:
        assert np.max(np.abs(gl - gr)) <= tilt + 1e-9
    if fc >= 300:
        assert abs(gl[0]) < 0.01 and abs(gr[0]) < 0.01          # 20 Hz: Side cut, both ~0 dB



@pytest.mark.parametrize("n", range(1, 9))
def test_preset_menu_item(n):
    name, curve, angles = PRESETS[n - 1]
    h = host()
    # start from something that matches no preset, so every slider really changes
    for i in range(5):
        h.host_slider(21 + 2 * i, 1000 + i)
        h.host_slider(22 + 2 * i, -7)
    h.host_slider(12, 1 - curve)
    h.gfx_frame(-1, -1)
    h.automations()
    assert h.read_var("gui_pre_match") == 0
    pick(h, n)
    menu = h.menus[-1]
    assert menu.startswith("#") and "Front (wide phantom centre)" in menu and "ChatGPT map" in menu
    for i in range(5):
        assert h.read_var(f"slider{21 + 2 * i}") == FREQS[i]
        assert h.read_var(f"slider{22 + 2 * i}") == angles[i]
    assert h.read_var("slider12") == curve
    assert h.automations() == set(range(21, 31)) | {12}
    h.gfx_frame(-1, -1)
    assert h.read_var("gui_pre_match") == n


def test_preset_apply_direct_and_dismiss():
    h = host()
    h.gfx_frame(-1, -1)
    h.menu_answer = 0                                  # menu dismissed: nothing changes
    h.automations()
    h.click(var(h, "gui_pre_x"), var(h, "gui_pre_y"))
    assert len(h.menus) == 1 and h.automations() == set()
    h.menu_answer = 1                                  # the greyed hint line: nothing changes
    h.click(var(h, "gui_pre_x"), var(h, "gui_pre_y"))
    assert h.automations() == set()
    # default = ChatGPT map; the current preset is ticked in the menu
    assert "!ChatGPT map" in h.menus[-1]
    h.host_slider(24, 61)
    h.gfx_frame(-1, -1)
    assert h.read_var("gui_pre_match") == 0           # custom


def test_old_preset_buttons_removed():
    src = PLUGIN.read_text(encoding="utf-8")
    assert "gui_gpt_x" not in src and "gui_air_x" not in src


# ---- Width Taps (slider7): 1 or 2 taps; 2nd tap at D * 1.584

@pytest.mark.parametrize("size", [(900, 740), (600, 400)])
def test_width_taps_buttons_and_second_delay(size):
    h = host(*size)
    h.gfx_frame(-1, -1)
    h.automations()
    assert h.read_var("slider7") == 0 and var(h, "gui_tap2_on") == 0
    h.click(var(h, "gui_tp1_x"), var(h, "gui_tp1_y"))
    assert h.read_var("slider7") == 1 and 7 in h.automations()
    h.gfx_frame(-1, -1)
    assert var(h, "gui_tap2_on") == 1
    # 15 ms @ 48 kHz: D = 720 samples -> 2nd tap floor(720 * 1.584 + 0.5) = 1140 -> 23.75 ms
    assert var(h, "gui_tap2_smp") == 1140
    assert abs(var(h, "gui_tap2_ms") - 23.75) < 1e-12
    h.host_slider(3, 40)                                     # capped like DMAX2 in the DSP
    h.gfx_frame(-1, -1)
    assert var(h, "gui_tap2_smp") == min(round(1920 * 1.584), var(h, "DMAX2"))
    h.click(var(h, "gui_tp0_x"), var(h, "gui_tp0_y"))
    assert h.read_var("slider7") == 0
    # the Low ITD section still sits below the Width rows
    assert var(h, "gui_cb40_y") > var(h, "gui_tp0_y")
    assert not [m for m in h._msgs if "error" in m.lower()]
