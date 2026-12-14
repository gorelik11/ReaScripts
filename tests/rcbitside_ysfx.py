"""Headless ysfx harness for RCBitSide (same EEL2 as REAPER)."""

import os
import sys
from pathlib import Path

import numpy as np
import pytest

YSFX_ROOT = Path(os.environ.get(
    "RCB_YSFX_ROOT", Path.home() / "projects/reascripts/.claude/worktrees/rcbitnova"))
PLUGIN = Path(__file__).resolve().parent.parent / "JSFX" / "RCBitSide V1.0"

def _mount_curve_probe():
    """host.py imports `tools.curve_probe.lib`: register <YSFX_ROOT>/tools/curve_probe as
    `tools.curve_probe`, with `tools` = THIS repo's tools folder (namespace)."""
    import importlib.util
    import types
    if "tools.curve_probe" in sys.modules:
        return
    root = Path(__file__).resolve().parent.parent
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    try:
        import tools
    except ImportError:
        tools = types.ModuleType("tools")
        tools.__path__ = [str(root / "tools")]
        sys.modules["tools"] = tools
    d = YSFX_ROOT / "tools" / "curve_probe"
    spec = importlib.util.spec_from_file_location(
        "tools.curve_probe", d / "__init__.py", submodule_search_locations=[str(d)])
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tools.curve_probe"] = mod
    spec.loader.exec_module(mod)
    tools.curve_probe = mod


try:
    _mount_curve_probe()
    from tools.curve_probe.host import JsfxHost    # noqa: E402
    from tools.curve_probe.lib import lib_path     # noqa: E402
    lib_path()
    HAVE_YSFX = True
except Exception:                                   # noqa: BLE001
    HAVE_YSFX = False

needs_ysfx = pytest.mark.skipif(not HAVE_YSFX, reason="ysfx probe lib not built (RCB_YSFX_ROOT)")


def mono(sr, seconds, seed=1):
    """(2, n) with L == R: white noise 0.1 + 220 Hz sine 0.3."""
    rng = np.random.default_rng(seed)
    n = int(sr * seconds)
    m = rng.standard_normal(n) * 0.1 + 0.3 * np.sin(2 * np.pi * 220.0 * np.arange(n) / sr)
    return np.vstack([m, m])


def stereo(sr, seconds, seed=1):
    rng = np.random.default_rng(seed)
    n = int(sr * seconds)
    x = rng.standard_normal((2, n)) * 0.1
    x[0] += 0.3 * np.sin(2 * np.pi * 220.0 * np.arange(n) / sr)
    return x


def run(sr, x, settings=None, changes=(), block=512, play=True, probe=None):
    """Process x through the plugin. changes = ((sample, slider, value), ...), each sample a
    multiple of `block` (the harness applies a change at the start of that block)."""
    for s, _, _ in changes:
        assert s % block == 0, f"change sample {s} is not a multiple of block {block}"
    h = JsfxHost(str(PLUGIN), srate=sr, block=block)
    if play:
        h.play()
    for n, v in (settings or {}).items():
        h.host_slider(n, v)
    pending = sorted(changes)
    y = np.zeros_like(x)
    for s in range(0, x.shape[1], block):
        e = min(s + block, x.shape[1])
        while pending and pending[0][0] <= s:
            _, n, v = pending.pop(0)
            h.host_slider(n, v)
        y[:, s:e] = h.process(x[:, s:e], block=e - s)
        if probe:
            probe(h, s, e)
    return y, h


def k_for(sr):
    return 2048 if sr <= 48000 else 4096 if sr <= 96000 else 8192


def mid_ok(y, x, lat, start=0):
    """Mid criterion: (L+R)/2 == M_in[n-LAT] within 2^-50 * max|M|."""
    m = (y[0, lat + start:] + y[1, lat + start:]) / 2
    ref = x[0, start:x.shape[1] - lat]
    return np.max(np.abs(m - ref)) <= 2.0 ** -50 * np.max(np.abs(x[0]))


PASSTHROUGH = Path(__file__).resolve().parent / "fixtures" / "passthrough.jsfx"


def host_io(x, sr):
    """x as it comes out of the ysfx host through an empty plugin: the host's own I/O moves
    samples by ~1e-16 (measured), so "bit-exact" in these tests means equal to this."""
    h = JsfxHost(str(PASSTHROUGH), srate=sr)
    return h.process(x)


def wrap180(d):
    return d - 360 * np.floor((np.asarray(d, dtype=float) + 180) / 360)


def engine_phase(h):
    """The engine's per-bin Panorama phase (deg), K/2 + 1 bins."""
    K = int(h.read_var("K"))
    return h.read_mem(int(h.read_var("PHE")), K // 2 + 1)


def motion_hops(sr, old_points, new_points, curve="zones"):
    """Kernel generations a change needs under the per-bin <= 20 deg/hop rule."""
    import sys as _s
    _s.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import rcbitside_oracle as O
    K = k_for(sr)
    f = np.arange(K // 2 + 1) * sr / K
    d = wrap180(O.phase_curve(f, new_points, curve, sr, K) - O.phase_curve(f, old_points, curve, sr, K))
    return int(np.ceil(np.max(np.abs(d)) / 20 - 1e-12))
