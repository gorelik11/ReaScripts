# RCBitSide V1.0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One JSFX that stereoizes a mono track with three switchable parts — Width (exact delayed copy in Side), Panorama (Mid→Side phase map), Low ITD (±0.7 ms below 1 kHz) — keeping Mid = the original in parts 1–2.

**Architecture:** M/S core with a constant latency `LAT`. Part 1 reads a delay ring. Parts 2 and 3-IPD share ONE FFT overlap-add engine that convolves Mid with a single designed Side kernel (unity magnitude, phase φ(f)). Part 3-Time uses a second engine pass: a fixed linear-phase low-pass of one channel, whose delayed-minus-undelayed difference is added, so τ = 0 is an exact identity. Python oracle defines every kernel; ysfx runs the real EEL2 headless.

**Tech Stack:** JSFX/EEL2 (REAPER 7), Python 3 at `~/.venvs/madmom/bin/python` (numpy, scipy, pytest), ysfx probe from `~/projects/reascripts/.claude/worktrees/rcbitnova/tools/curve_probe` (`JsfxHost`).

**Spec:** `docs/superpowers/specs/2026-12-14-rcbitside-design.md` (read it first; §2 holds the listening results the defaults come from).

## Global Constraints

- Work in worktree `~/projects/reascripts/.worktrees/rcbitside`, branch `rcbitside`. Run tests with `~/.venvs/madmom/bin/python -m pytest`.
- Plugin file `JSFX/RCBitSide V1.0`, first line `desc:RCBitSide V1.0 - Mono-safe Side: Width, Panorama, Low ITD`. REAPER identifies JSFX by `desc:`.
- Mid (parts 1–2, part 3 off): `(L_out + R_out)/2 == M_in[n − LAT]` within `2^-50 · max|M|` (only the rounding of M ± S).
- All level controls are powers of two: `g = 2^bits`, slider step **0.05 bit**. At rest the gain is exactly `2^bits`; only ramps (5 ms linear) are off-grid.
- Width delay `D = round(ms · srate / 1000)` integer samples; default **15 ms**; default level **−2.5 bit**.
- Latency: kernel length `K = 2048` for srate ≤ 48 kHz, `4096` ≤ 96 kHz, `8192` above; hop `Hh = K`; FFT size `2K`; `LAT = Hh + K/2`; constant regardless of toggles; `pdc_delay = LAT`, `pdc_bot_ch = 0`, `pdc_top_ch = 2`, set in `@init` AND `@slider`.
- FFT buffers: each `fft()` buffer must sit inside one 65536-word page (RCBitNova V0.7 lesson — misaligned buffers corrupt silently). Allocate engine memory from page-aligned bases.
- State needed while stopped is built in `@init`/`@slider`, never only in `@block`/`@sample` (RCBitNova V1.1–V1.2 lesson). Every GUI writer rebuilds inline and calls `slider_automate` (`@slider` is not guaranteed after GUI clicks).
- Slider numbers are fixed by Task 1 and never renumbered (REAPER addresses params by slider number order).
- No EQ, no diffuser, no drift, no narrowing (spec §3 non-goals). CPU target: ≤ 1 % per instance at 96 kHz in REAPER's Performance Meter with all parts on.

### Slider map (fixed)

| # | Name | Range / default |
|---|---|---|
| 1 | Width On | {Off,On}, 1 |
| 2 | Width Level (bit) | −12…0 step 0.05, −2.5 |
| 3 | Width Delay (ms) | 1…40 step 0.5, 15 |
| 4 | Width Polarity | {+,−}, 0 |
| 10 | Panorama On | {Off,On}, 0 |
| 11 | Panorama Level (bit) | −12…0 step 0.05, −2.5 |
| 12 | Panorama Curve | {Zones,Smooth}, 0 |
| 21,23,25,27,29 | P1…P5 Freq (Hz) | 20…20000, defaults 250, 1000, 4000, 8000, 14000 |
| 22,24,26,28,30 | P1…P5 Angle (deg) | −180…180 step 1, defaults 25, 60, 120, 160, 180 |
| 40 | Low ITD On | {Off,On}, 0 |
| 41 | Low ITD Shift (ms) | −0.7…0.7 step 0.01, 0 (negative = image left) |
| 42 | Low ITD Crossover (Hz) | 200…1500 step 10, 1000 |
| 43 | Low ITD Mode | {Time,Phase}, 0 |

Presets (GUI buttons + `.rpl`): **ChatGPT map** = defaults above; **±90 Air** = angles +90, −90, +90, −90, +90, Curve = Zones.

## Review Focus

1. **Transport stopped / project reload** — pdc_delay, kernels and Width delay must be valid right after `@init` with no audio (test in Task 1 and Task 3: build host, never `play()`, read vars).
2. **Kernel swap under audio** (automating a point or the Curve switch) — no click: crossfade old/new engine output over one hop; test max |Δ| sample-to-sample in Task 3.
3. **Sample-rate change 48k → 96k mid-session** — K, LAT, D recomputed in `@init` (REAPER re-runs it); test at 44.1/48/96 kHz in Tasks 2–4.
4. **Already-stereo input** — S_in passes through untouched (spec §5); test in Task 2 with a stereo signal.
5. **±90 Zones has no level holes at zone borders** (the round-3 finding) — per-band Side/Mid within 1 dB from 100 Hz to 16 kHz; test in Task 3.

---

### Task 1: Skeleton, slider map, harness, constant latency

**Files:**
- Create: `JSFX/RCBitSide V1.0`
- Create: `tests/rcbitside_ysfx.py` (harness), `tests/test_rcbitside_core.py`

**Interfaces:**
- Produces (EEL vars readable via `JsfxHost.read_var`): `K`, `LAT`, `D`, `g_w` (current Width gain), `g_p`.
- Produces (Python, `tests/rcbitside_ysfx.py`): `PLUGIN = Path("JSFX/RCBitSide V1.0")`; `run(sr, x, settings: dict[int, float], changes=((sample, slider, value), ...), block=512) -> (np.ndarray (2, n), JsfxHost)`; `needs_ysfx` skip marker; `mono(sr, seconds, seed) -> (2, n)` test signal with L == R (pink-ish noise + 220 Hz sine, level 0.1).
- Harness mounts `curve_probe` exactly like `.codex_tmp/freqphaser-v1/tests/freqphaser_ysfx.py` `_mount_curve_probe`, but under the module name `curve_probe` (this repo has no `tools` package). Root from env `RCB_YSFX_ROOT`, default the rcbitnova worktree.

- [ ] **Step 1: Write failing tests** in `tests/test_rcbitside_core.py`:
  - `test_compiles_and_has_slider_map`: host loads; for each slider number in the map, `read_var(f"slider{n}")` equals its default.
  - `test_latency_constant_without_playback` (sr ∈ 44100, 48000, 96000): host built, `play()` never called → `pdc_delay() == LAT == K + K/2` with K per Global Constraints.
  - `test_all_parts_off_is_delayed_identity`: sliders 1,10,40 = 0; stereo random input → `y[:, LAT:] == x[:, :-LAT]` bit-exact.
- [ ] **Step 2: Run** `~/.venvs/madmom/bin/python -m pytest tests/test_rcbitside_core.py -v` → FAIL (file missing).
- [ ] **Step 3: Implement** skeleton: slider declarations (table above, all visible), `@init` computes K/LAT and page-aligned memory map (delay ring for M of length ≥ LAT + 40 ms + 1, power-of-two with mask; S_in ring of length LAT), `@slider` recomputes D, gain targets, pdc; `@sample` writes rings and outputs `M[n−LAT] ± S_in[n−LAT]`.
- [ ] **Step 4: Run tests** → PASS.
- [ ] **Step 5: Commit** `feat(rcbitside): skeleton, slider map, constant latency`.

### Task 2: Part 1 — Width

**Files:** Modify `JSFX/RCBitSide V1.0`; Test `tests/test_rcbitside_width.py`

**Interfaces:** Consumes Task 1 rings and `run`. Produces `S_width` added to the Side sum.

- [ ] **Step 1: Failing tests:**
  - `test_mid_is_original` (44.1/48/96 k; settings {1:1}): `(y0+y1)/2` vs `x0[n−LAT]` within `2^-50·max`.
  - `test_side_is_exact_delayed_copy`: settings {1:1, 2:−2.5, 3:15}; `S = (y0−y1)/2`; after 10 ms ramp, `S[n] == 2**-2.5 * x0[n − LAT − D]` within `2^-50·max`, `D == round(0.015*sr)`.
  - `test_polarity_mirrors`: slider4=1 → S equals minus the above.
  - `test_level_grid_values`: slider2 = −3.05 → steady gain read via `read_var("g_w") == 2**-3.05`.
  - `test_toggle_jump_ramped`: change slider1 0→1 at sample 48000 → S reaches full gain within 5 ms ± 1 sample, and max |ΔS| per sample ≤ 2^-2.5 · max|Δx| + 2^-2.5·max|x|/(0.005·sr) + 1e-12 (no step).
  - `test_stereo_input_side_passes`: stereo noise input, Width off → `(y0−y1)/2 == S_in[n−LAT]`; Width on → equals `S_in + S_width`.
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** Width: `s_w = sign · g_w · M[n − LAT − D]`, `g_w` ramps linearly to `target = On ? 2^bits : 0` over `0.005·srate` samples, then snaps to the exact target.
- [ ] **Step 4: Run** all rcbitside tests → PASS.
- [ ] **Step 5: Commit** `feat(rcbitside): part 1 Width (exact delayed copy, bit-grid level)`.

### Task 3: Part 2 — Panorama engine and kernel design

**Files:**
- Create: `tools/rcbitside_oracle.py`, `tests/test_rcbitside_oracle.py`, `tests/test_rcbitside_panorama.py`
- Modify: `JSFX/RCBitSide V1.0`

**Interfaces:**
- Produces (Python): `phase_curve(freqs_hz: np.ndarray, points: list[tuple[float, float]], curve: str) -> np.ndarray` (degrees per frequency); `side_kernel(sr: int, points, curve, ipd: tuple[float, float, float] | None) -> np.ndarray` (real, length K, centred at K/2); `side_from_mid(m: np.ndarray, kernel) -> np.ndarray` (direct convolution, aligned so output n uses kernel centre).
- Produces (EEL): engine functions `eng_build(points…)` (writes the kernel spectrum of the next kernel), `eng_hop()` (one overlap-add hop), and var `kern_gen` (increments on each committed rebuild).
- Curve rules (the algorithm the tests do not determine):
  - Work in log-frequency. **Zones**: φ is constant per point inside its zone; zone borders at geometric midpoints between points; across each border φ moves linearly over a raised-cosine transition **1/6 octave** wide. **Smooth**: monotone cubic (PCHIP) through the points in log-f. Below the first point and above the last, hold the end angle.
  - Spectrum `H(f) = e^{jφ(f)}` for 0 < f < Nyquist (magnitude exactly 1); DC bin `= cos φ(0)`, Nyquist bin `= cos φ(Ny)` (must be real).
  - Kernel `= ifft(H)` rotated to centre K/2, Blackman-windowed over K, re-transformed for the engine. Level is NOT in the kernel; `g_p = 2^bits` multiplies the engine output.
  - Low-ITD Phase mode adds to `H` below crossover fc: `+ j·sign(τ)·a` with `a = min(1, tan(π · 500 · |τ|))`, faded out over 1/3 octave above fc (Task 4 uses this; here just accept the parameter).
  - Engine: overlap-add, hop K, FFT 2K, one complex multiply per hop. Kernel rebuild in `@slider` and in GUI writers (inline); a rebuild arms a crossfade: during the next hop both old and new kernels run and outputs are linearly crossfaded.

- [ ] **Step 1: Oracle tests** `tests/test_rcbitside_oracle.py`:
  - `test_zones_hold_angle`: ChatGPT points, f = 500 Hz → φ = 25 ± 0.01; f = 2000 → 60; f = 20 → 25; f = 18000 → 180.
  - `test_zones_transition_width`: at the 250/1000 border (500 Hz) φ = 42.5; at 500·2^(±1/12) φ ∈ (25, 60) exclusive; outside ±1/12 octave exactly 25 or 60.
  - `test_kernel_unity_magnitude`: `|rfft(kernel)|` within ±0.1 dB from 100 Hz to 16 kHz at 48 k and 96 k.
  - `test_pm90_no_holes`: ±90 Air, `side_from_mid` on white noise → Side/Mid per third-octave within 1 dB, 100 Hz–16 kHz.
- [ ] **Step 2: Run** → FAIL; **Step 3:** implement oracle; **Step 4:** PASS; commit `feat(rcbitside): panorama kernel oracle`.
- [ ] **Step 5: JSFX tests** `tests/test_rcbitside_panorama.py`:
  - `test_jsfx_matches_oracle` (48 k, 96 k; ChatGPT and ±90 Air; Width off): `S = (y0−y1)/2` after 2·LAT equals `2**-2.5 · side_from_mid(x0, side_kernel(...))` shifted by LAT, max error ≤ 1e-9 · max|x|.
  - `test_mid_untouched_with_panorama`: same Mid criterion as Task 2.
  - `test_valid_without_playback`: host never played; `read_var("kern_gen") ≥ 1` after `@init`.
  - `test_point_change_no_click`: automate P3 Angle 120 → −90 at sample 96000 → `kern_gen` increments, and max |ΔS| in the hop around the change ≤ 1.5 × max |ΔS| of the 1 s before.
  - `test_width_and_panorama_add`: both on → S equals sum of the two individually rendered Sides (≤ 1e-9).
- [ ] **Step 6: Run** → FAIL; **Step 7:** implement engine + build in JSFX; **Step 8:** PASS; **Step 9:** commit `feat(rcbitside): part 2 Panorama engine`.

### Task 4: Part 3 — Low ITD (Time and Phase modes)

**Files:** Modify `JSFX/RCBitSide V1.0`, `tools/rcbitside_oracle.py`; Test `tests/test_rcbitside_itd.py`

**Interfaces:** Consumes the Task 3 engine (second kernel slot) and `side_kernel(..., ipd=(tau_ms, fc, sign))`. Produces `lowpass_kernel(sr, fc) -> np.ndarray` (linear-phase, length K, unity passband, −6 dB at fc, Blackman-windowed sinc).

- Time mode algorithm: `lp = engine(lowpass_kernel, X)` where X is the channel to delay (τ < 0 → delay R, image left; τ > 0 → delay L, image right); `X_out = X[n−LAT] + lp[n − d] − lp[n]`, `d = round(|τ|·srate/1000)`; the other channel `= its input[n−LAT]`. τ = 0 → exact identity.

- [ ] **Step 1: Failing tests:**
  - `test_time_zero_is_identity`: {40:1, 41:0} → output == Task 1 identity bit-exact.
  - `test_time_shift_lag` (96 k, τ = +0.5): cross-correlation peak of low-passed (< 500 Hz) L vs R at lag +48 samples; high-passed (> 3 kHz) L vs input within −80 dB.
  - `test_time_mono_comb`: mono sweep, τ = 0.5 ms → mono sum gain at 250/500 Hz = 2·|cos(π f τ)| within 0.3 dB (−0.7 / −3.0 dB re 2).
  - `test_phase_mode_mid_exact`: {40:1, 41:0.5, 43:1} → Mid criterion holds; IPD between L and R at 300 Hz = `2·atan(min(1, tan(π·500·0.0005)))` ± 3°; sign flips with τ.
  - `test_itd_respects_srate`: d at 44.1 k = round(0.5·44.1) = 22.
- [ ] **Step 2: Run** → FAIL; **Step 3:** implement; **Step 4:** PASS; **Step 5:** commit `feat(rcbitside): part 3 Low ITD (Time, Phase)`.

### Task 5: Meters

**Files:** Modify `JSFX/RCBitSide V1.0`; Test `tests/test_rcbitside_meters.py`

**Interfaces:** Produces EEL vars `m_sm_db` (Side/Mid dB), `m_stmono_db` (stereo louder than mono, dB), `m_corr` (L/R correlation), `m_mono_exact` (1 when part 3 is off or τ = 0 in Time mode, else 0). One-pole energy averages, τ = 300 ms, updated per sample, read in `@gfx`.

- [ ] **Step 1: Failing tests** (Width on at −2.5 bit, mono noise, after 2 s): `m_sm_db` = −15.05 ± 0.3; `m_stmono_db` = 0.13 ± 0.03; `m_corr` = (1−2^-5)/(1+2^-5) ± 0.01; `m_mono_exact` = 1; with {40:1, 41:0.5} → 0.
- [ ] **Step 2–4:** run FAIL → implement → PASS. **Step 5:** commit `feat(rcbitside): meters`.

### Task 6: GUI — frontal arc, sliders, presets ("make it beautiful")

**Files:** Modify `JSFX/RCBitSide V1.0` (`@gfx`); Create `RCBitSide V1.0.rpl` presets (ChatGPT map, ±90 Air); Test `tests/test_rcbitside_gui.py`

**Interfaces:** Consumes all slider numbers and meter vars. Read the `reaper-jsfx-ui` skill before drawing.

Layout (spec §6): three section headers with checkboxes (Width / Panorama / Low ITD); centre: frontal head with an arc left–top–right; five draggable glowing points coloured by frequency (warm low → cold high), position on the arc = angle (−180…180 mapped so 0° = left end, 90° = top, 180° = right end, negatives drawn mirrored inside the arc), the φ(f) curve drawn under the arc; Low ITD shown as an arrow left/right of the head labelled with τ in ms; meter strip (Side/Mid, stereo−mono, correlation, "MONO = ORIGINAL" lamp); preset buttons.

- [ ] **Step 1: Failing tests** (JsfxHost `gfx_open`, `gfx_frame`, `click`):
  - `test_gfx_compiles_and_draws`: `gfx_open(900, 560)`; one frame without errors.
  - `test_drag_point_writes_slider_and_rebuilds`: drag P3 to the top of the arc → slider26 ≈ 90 ± 2, `kern_gen` incremented WITHOUT `request_slider()`, slider26 in `automations()`.
  - `test_section_checkbox_toggles`: click Width header → slider1 flips, in `automations()`.
  - `test_preset_button`: click "±90 Air" → angles = +90, −90, +90, −90, +90 and `kern_gen` incremented.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5:** commit `feat(rcbitside): GUI arc, presets`.

### Task 7: Install, live verification, Polish manual

**Files:** Create `JSFX/RCBitSide V1.0 - instrukcja (PL).md`; Create `tools/rcbitside_live_check.lua` (read-only measurements are done in Python on renders).

- [ ] **Step 1:** Copy `JSFX/RCBitSide V1.0` to `~/Library/Application Support/REAPER/Effects/RCBitSide V1.0`.
- [ ] **Step 2 (live, hibiki, one labelled request):** on project `/Volumes/Project 1/1/Agata Spring Side_v1.RPP` save a copy first (`project save path=…_v7_rcbitside.RPP`), add RCBitSide V1.0 as TRACK FX on a NEW track holding a copy of the Agata Spring item (original track untouched), Width on −2.5 bit 15 ms. Render time selection 32-bit float to the scratchpad.
- [ ] **Step 3:** Python check of the render: Mid vs source within float32 rounding except item-edge fades; Side == 2^-2.5·x[n−D]; repeat with Panorama ChatGPT map and with Low ITD Time τ = 0.5 (expected mono comb).
- [ ] **Step 4:** Ask Dima to open REAPER's Performance Meter at 96 kHz with all parts on → expect ≤ 1 %; ask for the ear check and a GUI look.
- [ ] **Step 5:** Polish manual (pattern: `Freqphaser 1.2 - instrukcja (PL).md`): purpose, three parts, mono rule, presets, the τ = 0.7 ms → 714 Hz mono notch warning.
- [ ] **Step 6:** Commit `docs(rcbitside): live verification, Polish manual`. Publishing to `gorelik11/JSFX` only after Dima's ear approval (separate request).
