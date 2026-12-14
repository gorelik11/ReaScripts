"""RCBitSide kernel oracle -- exact Python reference for the JSFX kernels.

The JSFX adds a Side signal S = kernel * Mid via FFT overlap-add with a
kernel of length K.  Every kernel the plugin builds is defined here; the EEL2
port copies these formulas and is compared against this module within 1e-9.

Conventions
-----------
* K = k_for(sr).  Spectra live on the K-point grid: bin k (0..K/2) has
  frequency f_k = k*sr/K.
* All kernels are real, length K, centred at sample K/2 (constant latency
  K/2).  A factor (-1)^k in the spectrum = delay of K/2 samples.
* Angles are in degrees.
"""
import math

import numpy as np

__all__ = [
    "k_for", "sorted_points", "step", "unwrapped_angles", "zone_edges",
    "zone_s", "pchip_slopes", "pchip_eval", "phase_curve", "blackman_periodic",
    "pan_kernel", "ipd_kernel", "lowpass_kernel", "highpass_kernel",
    "side_from_mid",
]


def k_for(sr):
    """Kernel/FFT length: 2048 if sr <= 48000, 4096 if sr <= 96000, else 8192."""
    if sr <= 48000:
        return 2048
    if sr <= 96000:
        return 4096
    return 8192


def sorted_points(points):
    """Sort (f, a) points by frequency, stable (equal f keep list order).

    Then for i >= 1: if f_i <= f_{i-1} set f_i = f_{i-1} + 1 Hz (applied in
    order, so three points at 500 become 500, 501, 502).
    """
    pts = sorted(((float(f), float(a)) for f, a in points), key=lambda p: p[0])
    out = []
    for i, (f, a) in enumerate(pts):
        if i >= 1 and f <= out[-1][0]:
            f = out[-1][0] + 1.0
        out.append((f, a))
    # keep ints looking like ints for readability in comparisons
    return [(_num(f), _num(a)) for f, a in out]


def _num(x):
    return int(x) if float(x).is_integer() else x


def step(a_from, a_to):
    """Shortest signed angle step, ties pass through 0.

    raw = a_to - a_from; if |raw| <= 180 return raw,
    else return raw - 360*sign(raw).
    (90 -> -90 = -180, i.e. through 0; 170 -> -170 = +20.)
    """
    raw = float(a_to) - float(a_from)
    if abs(raw) <= 180.0:
        return raw
    return raw - 360.0 * math.copysign(1.0, raw)


def unwrapped_angles(pts):
    """u_0 = a_0, u_i = u_{i-1} + step(a_{i-1}, a_i).  pts already sorted."""
    u = [float(pts[0][1])]
    for i in range(1, len(pts)):
        u.append(u[-1] + step(pts[i - 1][1], pts[i][1]))
    return u


def zone_edges(f_b, delta, sr, K):
    """Transition edges of a zone border at f_b (delta is accepted but unused).

    W    = max(f_b*(2^(1/12) - 2^(-1/12)), 16 * sr / K)   [Hz]  (16-bin floor)
    f_lo = (-W + sqrt(W^2 + 4 f_b^2)) / 2
    f_hi = f_lo + W                     (so f_lo * f_hi = f_b^2)
    """
    f_b = float(f_b)
    W = max(f_b * (2.0 ** (1.0 / 12.0) - 2.0 ** (-1.0 / 12.0)), 16.0 * sr / K)
    f_lo = (-W + math.sqrt(W * W + 4.0 * f_b * f_b)) / 2.0
    return f_lo, f_lo + W


def zone_s(f, f_lo, f_hi):
    """Raised-cosine step, LINEAR in f.

    s = 0 for f <= f_lo, 1 for f >= f_hi, else
    s = (1 - cos(pi*v))/2 with v = (f - f_lo) / (f_hi - f_lo)   (f_hi - f_lo = W).
    """
    f = np.asarray(f, dtype=float)
    s = np.zeros_like(f)
    s[f >= f_hi] = 1.0
    mid = (f > f_lo) & (f < f_hi)
    v = (f[mid] - f_lo) / (f_hi - f_lo)
    s[mid] = (1.0 - np.cos(np.pi * v)) / 2.0
    return s


def _edge_case(h0, h1, m0, m1):
    """scipy PCHIP endpoint slope (three-point, shape preserving).

    d = ((2 h0 + h1) m0 - h0 m1) / (h0 + h1)
    if sign(d) != sign(m0):                        d = 0
    if sign(m0) != sign(m1) and |d| > 3|m0|:       d = 3 m0
    (second rule applied after the first, as scipy does.)
    """
    d = ((2.0 * h0 + h1) * m0 - h0 * m1) / (h0 + h1)
    if np.sign(d) != np.sign(m0):
        d = 0.0
    if np.sign(m0) != np.sign(m1) and abs(d) > 3.0 * abs(m0):
        d = 3.0 * m0
    return d


def pchip_slopes(xs, ys):
    """Fritsch-Carlson PCHIP knot slopes, identical to scipy.PchipInterpolator.

    h_k = x_{k+1} - x_k, m_k = (y_{k+1} - y_k)/h_k   (k = 0..n-2)
    Two points: d_0 = d_1 = m_0.
    Interior k = 1..n-2 (left secant m_{k-1}, right secant m_k):
      d_k = 0 if sign(m_{k-1}) != sign(m_k) or m_{k-1} == 0 or m_k == 0,
      else with w1 = 2 h_k + h_{k-1}, w2 = h_k + 2 h_{k-1}:
           d_k = (w1 + w2) / (w1/m_{k-1} + w2/m_k)
    Endpoints: d_0 = _edge_case(h_0, h_1, m_0, m_1),
               d_{n-1} = _edge_case(h_{n-2}, h_{n-3}, m_{n-2}, m_{n-3}).
    """
    xs = np.asarray(xs, dtype=float)
    ys = np.asarray(ys, dtype=float)
    n = len(xs)
    h = np.diff(xs)
    m = np.diff(ys) / h
    if n == 2:
        return np.array([m[0], m[0]])
    d = np.zeros(n)
    for k in range(1, n - 1):
        ml, mr = m[k - 1], m[k]
        if np.sign(ml) != np.sign(mr) or ml == 0.0 or mr == 0.0:
            d[k] = 0.0
        else:
            w1 = 2.0 * h[k] + h[k - 1]
            w2 = h[k] + 2.0 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / ml + w2 / mr)
    d[0] = _edge_case(h[0], h[1], m[0], m[1])
    d[-1] = _edge_case(h[-1], h[-2], m[-1], m[-2])
    return d


def pchip_eval(xs, ys, d, xq):
    """Cubic Hermite evaluation on [x_0, x_{n-1}] (xq outside is clamped).

    Segment k with x_k <= x <= x_{k+1} (last segment includes its right end),
    h = x_{k+1} - x_k, t = (x - x_k)/h:
      y = h00 y_k + h10 h d_k + h01 y_{k+1} + h11 h d_{k+1}
      h00 = 2t^3 - 3t^2 + 1, h10 = t^3 - 2t^2 + t,
      h01 = -2t^3 + 3t^2,    h11 = t^3 - t^2.
    """
    xs = np.asarray(xs, dtype=float)
    ys = np.asarray(ys, dtype=float)
    d = np.asarray(d, dtype=float)
    xq = np.clip(np.asarray(xq, dtype=float), xs[0], xs[-1])
    k = np.clip(np.searchsorted(xs, xq, side="right") - 1, 0, len(xs) - 2)
    h = xs[k + 1] - xs[k]
    t = (xq - xs[k]) / h
    t2 = t * t
    t3 = t2 * t
    return ((2 * t3 - 3 * t2 + 1) * ys[k] + (t3 - 2 * t2 + t) * h * d[k]
            + (-2 * t3 + 3 * t2) * ys[k + 1] + (t3 - t2) * h * d[k + 1])


def phase_curve(freqs_hz, points, curve, sr, K):
    """Side phase phi(f) in degrees.

    Points -> sorted_points -> unwrapped knot angles u_i (see unwrapped_angles).

    curve == "zones":
      phi(f) = u_0 + sum_{i>=1} Delta_i * s_i(f),  Delta_i = u_i - u_{i-1},
      s_i = zone_s(f, *zone_edges(f_i, Delta_i, sr, K)).  Point i-1 holds its
      angle from its frequency up to the border at f_i.  f <= 0 -> u_0.
    curve == "smooth":
      PCHIP (pchip_slopes / pchip_eval) on (ln f_i, u_i); phi = u_0 for
      f <= f_0 (incl. f <= 0), u_last for f >= f_last.  One point -> u_0.
    """
    f = np.asarray(freqs_hz, dtype=float)
    pts = sorted_points(points)
    u = unwrapped_angles(pts)
    fs = [float(p[0]) for p in pts]
    if curve == "zones":
        phi = np.full(f.shape, u[0], dtype=float)
        for i in range(1, len(pts)):
            delta = u[i] - u[i - 1]
            f_lo, f_hi = zone_edges(fs[i], delta, sr, K)
            phi = phi + delta * zone_s(f, f_lo, f_hi)
        return phi
    if curve == "smooth":
        if len(pts) == 1:
            return np.full(f.shape, u[0], dtype=float)
        xs = np.log(np.array(fs))
        ys = np.array(u)
        d = pchip_slopes(xs, ys)
        phi = np.empty(f.shape, dtype=float)
        lo = f <= fs[0]
        hi = f >= fs[-1]
        mid = ~lo & ~hi
        phi[lo] = u[0]
        phi[hi] = u[-1]
        phi[mid] = pchip_eval(xs, ys, d, np.log(f[mid]))
        return phi
    raise ValueError("curve must be 'zones' or 'smooth'")


def blackman_periodic(K):
    """Periodic Blackman: w[n] = 0.42 - 0.5 cos(2 pi n/K) + 0.08 cos(4 pi n/K),
    n = 0..K-1 (== np.blackman(K+1)[:K]); w[0] = 0, peak at n = K/2."""
    return np.blackman(K + 1)[:K]


def tilt_limit(a, b, max_tilt_db):
    """Largest |a| (in-phase Side, Level included) for which the L/R level difference
    10 log10(((1+a)^2+b^2)/((1-a)^2+b^2)) stays <= max_tilt_db; inf if it never reaches it.
    Solves q a^2 - a + q (1 + b^2) = 0, q = (r-1)/(2(r+1)), r = 10^(X/10), smaller root."""
    r = 10 ** (max_tilt_db / 10)
    q = (r - 1) / (2 * (r + 1))
    d = 1 - 4 * q * q * (1 + b * b)
    lim = (1 - np.sqrt(np.maximum(d, 0))) / (2 * q)
    return np.where(d > 0, lim, np.inf)


def pan_kernel(sr, points, curve, center=1.0, level_bits=0.0, max_tilt_db=0.0, low_cut_hz=0):
    """Panorama kernel, length K = k_for(sr).

    Bins k = 0..K/2, f_k = k sr/K, phi = phase_curve(f_k) (degrees):
      H_k     = exp(j phi(f_k) pi/180) * (-1)^k      0 < k < K/2
      H_0     = cos(phi(0))                         (phi(0) = u_0)
      H_{K/2} = cos(phi(sr/2)) * (-1)^{K/2}
    h = irfft(H, K) (h[n] = (1/K)[H_0 + H_{K/2}(-1)^n
                      + 2 sum_{0<k<K/2} Re(H_k e^{j 2 pi k n/K})]),
    then h *= blackman_periodic(K).  Real, centred at K/2, h[0] = 0.
    center c (Panorama Center / 100) scales the in-phase part: H_k = (c cos + j sin) (-1)^k.
    """
    K = k_for(sr)
    k = np.arange(K // 2 + 1)
    fk = k * sr / K
    rad = phase_curve(fk, points, curve, sr, K) * (np.pi / 180.0)
    sgn = np.where(k % 2 == 0, 1.0, -1.0)
    re = center * np.cos(rad)
    G = np.ones_like(fk)
    if low_cut_hz > 0:                       # Low Cut: LR4 magnitude, zero phase
        r4 = (fk / low_cut_hz) ** 4
        G = r4 / (1 + r4)
    if max_tilt_db > 0:                      # Max tilt: clamp the in-phase part per bin
        gg = 2.0 ** level_bits * G
        with np.errstate(divide="ignore", invalid="ignore"):
            lim = np.where(gg > 0, tilt_limit(gg * re, gg * np.sin(rad), max_tilt_db) / gg, np.inf)
        re = np.sign(re) * np.minimum(np.abs(re), lim)
    plain = center == 1 and max_tilt_db <= 0 and low_cut_hz <= 0
    H = np.exp(1j * rad) * sgn if plain else G * (re + 1j * np.sin(rad)) * sgn
    H[0] = G[0] * re[0]
    H[-1] = G[-1] * re[-1] * sgn[-1]
    return np.fft.irfft(H, K) * blackman_periodic(K)


def ipd_kernel(sr, tau_ms, fc):
    """Inter-channel phase (IPD) kernel, length K = k_for(sr).

    a = min(1, tan(pi * 500 * |tau| / 1000))           (tau in ms)
    G(f) = 1                                  f <= fc
         = (1 + cos(pi * 3 * log2(f/fc))) / 2  fc < f < fc 2^(1/3)
         = 0                                  f >= fc 2^(1/3)
    H_k = -j sign(tau) a G(f_k) (-1)^k  for 0 < k < K/2;  H_0 = H_{K/2} = 0.
    h = irfft(H, K) * blackman_periodic(K).  tau == 0 -> all zeros.
    """
    K = k_for(sr)
    if tau_ms == 0:
        return np.zeros(K)
    a = min(1.0, math.tan(math.pi * 500.0 * abs(tau_ms) / 1000.0))
    k = np.arange(K // 2 + 1)
    fk = k * sr / K
    G = np.zeros_like(fk)
    G[fk <= fc] = 1.0
    top = fc * 2.0 ** (1.0 / 3.0)
    mid = (fk > fc) & (fk < top)
    G[mid] = (1.0 + np.cos(np.pi * np.log2(fk[mid] / fc) * 3.0)) / 2.0
    sgn = np.where(k % 2 == 0, 1.0, -1.0)
    H = (-1j * math.copysign(1.0, tau_ms) * a) * G * sgn
    H[0] = 0.0
    H[-1] = 0.0
    return np.fft.irfft(H, K) * blackman_periodic(K)


def lowpass_kernel(sr, fc):
    """Linear-phase low-pass, length K = k_for(sr), centred at K/2.

    n = 0..K-1, t = n - K/2, c = 2 fc / sr:
      h[n] = c * sinc(c t)      (sinc(x) = sin(pi x)/(pi x), sinc(0) = 1)
      h *= kaiser(K+1, beta=10)[:K]   (np.kaiser; w[n] = I0(10 sqrt(1-(2n/K-1)^2)) / I0(10))
      h /= sum(h)               (DC gain exactly 1)
    """
    K = k_for(sr)
    t = np.arange(K) - K / 2
    c = 2.0 * fc / sr
    h = c * np.sinc(c * t) * np.kaiser(K + 1, 10.0)[:K]
    return h / np.sum(h)


def highpass_kernel(sr, fc):
    """Complementary high-pass: delta[K/2] - lowpass_kernel(sr, fc)."""
    h = -lowpass_kernel(sr, fc)
    h[len(h) // 2] += 1.0
    return h


def side_from_mid(m, kernel):
    """Latency-compensated side: y[n] = sum_k kernel[k] m[n + K/2 - k]
    (m = 0 outside its range); len(y) = len(m).
    == np.convolve(m, kernel)[K/2 : K/2 + len(m)]."""
    m = np.asarray(m, dtype=float)
    K = len(kernel)
    return np.convolve(m, kernel)[K // 2: K // 2 + len(m)]
