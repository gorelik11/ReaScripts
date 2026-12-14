# RCBitSide V1.0 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** One JSFX that stereoizes a mono track with three switchable parts — Width (exact delayed copy in Side), Panorama (Mid→Side phase map), Low ITD (±0.7 ms below 1 kHz) — keeping Mid = the original in parts 1–2 and in Low ITD Phase mode.

**Architecture:** Outputs are built as `L = L_in[n−LAT] + S_add`, `R = R_in[n−LAT] − S_add` (never rebuilt from M/S, so identity and S_in pass-through are bit-exact). Part 1 reads a delay ring of M. Parts 2 and 3-Phase are two spectral products in ONE instance-based FFT overlap-add engine on M. Part 3-Time is a second engine instance: a fixed linear-phase low-pass of both input channels; the delayed-minus-undelayed low band is added to one channel, so τ = 0 is an exact identity. A Python oracle defines every kernel; ysfx runs the real EEL2 headless.

**Tech Stack:** JSFX/EEL2 (REAPER 7), Python 3 at `~/.venvs/madmom/bin/python` (numpy, scipy, pytest), ysfx probe from `~/projects/reascripts/.claude/worktrees/rcbitnova/tools/curve_probe` (`JsfxHost`).

**Spec:** `docs/superpowers/specs/2026-12-14-rcbitside-design.md` (read it first; §2 holds the listening results the defaults come from).

**Review:** internal review 2026-12-14 (5 blockers, 7 major) and the Herdr Deep Review `/Users/macbook/hermes-runs/deep-review-20261214-0231-rcbitside/SUMMARY.md` (skeptic S1–S13, Dima's decisions) are folded in.

**Owner decisions (2026-12-14):** production-only plugin, no live-monitoring profile (large constant PDC is fine); Side high-pass in Width; panorama movement must be audible while dragging and automatable smoothly; CPU peaks are unacceptable (many instances) → Freqphaser 1.4 CPU architecture is mandatory (spec `.codex_tmp/freqphaser-v1/docs/superpowers/specs/2026-11-29-freqphaser-1.4-cpu-design.md`, D1–D4).

## Global Constraints

- Work in worktree `~/projects/reascripts/.worktrees/rcbitside`, branch `rcbitside`. Run tests with `~/.venvs/madmom/bin/python -m pytest`.
- Plugin file `JSFX/RCBitSide V1.0`, first line `desc:RCBitSide V1.0 - Mono-safe Side: Width, Panorama, Low ITD`. REAPER identifies JSFX by `desc:`.
- Output law: `L = L_in[n−LAT] + S_add`, `R = R_in[n−LAT] − S_add`, `S_add = S_width + S_pan + S_ipd`, then Time-mode Low ITD adds its term to one channel. All parts off → bit-exact delayed identity.
- Mid criterion (mono input, parts 1–2, Phase mode): `(L+R)/2 == M_in[n−LAT]` within `2^-50·max|M|`.
- Levels are powers of two: `g = 2^bits`, slider step **0.05 bit**. At rest the gain is exactly `2^bits` (tests compare to `2**read_var("slider2")`, never to a decimal literal). Only ramps (5 ms linear) are off-grid. Width "Off" = slider1 (spec §5 "Off" position).
- Integer delays everywhere use `floor(x + 0.5)` (EEL); tests use `math.floor(x + 0.5)`, never Python `round()`. Width `D = floor(ms·srate/1000 + 0.5)`, default **15 ms**, default level **−2.5 bit**.
- Engine: kernel length `K = 2048` (srate ≤ 48 kHz), `4096` (≤ 96 kHz), `8192` (above); hop `K`; FFT `2K` complex (max 16384 complex = 32768 words); `LAT = 2K + K/2` (block + one extra hop for the distributed output stage, Freqphaser 1.4 D1; ≈ 107–116 ms); constant regardless of toggles; `pdc_delay = LAT`, `pdc_bot_ch = 0`, `pdc_top_ch = 2`, set in `@init` AND `@slider`.
- Memory: every FFT/kernel/staging buffer gets its own 32768-word slot inside a 65536-aligned page (RCBitNova V0.7: misaligned FFT corrupts silently). `ifft` is unscaled (divide by 2K). Rings are powers of two ≥ needed length + 1, indexed with a mask.
- State needed while stopped is built in `@init`/`@slider`, never only in `@block`/`@sample`. Engines run every sample even when their part is off (history stays valid; switching on matches the oracle).
- Threading (skeptic S1): `@gfx` writes ONLY sliders (`slider_automate`) and a `gui_dirty` flag — never kernels. `@block` snapshots the curve inputs (sliders 5–6, 12, 21–30, 40–43, srate), compares with the last snapshot and, on change, starts a STAGED kernel build in the audio thread (Freqphaser 1.4 D3: a fixed number of stages per block, cost independent of srate). `@init`/`@slider` may build whole only before any audio has flowed (stopped transport). Commits happen only at hop boundaries.
- CPU architecture (Freqphaser 1.4, mandatory): D1 output stage one hop late; D2 each hop's partitioned convolution spread evenly across the next hop (no burst at the boundary); D3 staged kernel build; D4 idle engine — a part that is off does no FFT; on switch-on a history stage rebuilds its input spectra from an input-history ring before the first commit, so the output matches the oracle immediately. Acceptance (ysfx, 96 kHz, buffer 128): neutral instance avg ≤ 0.3 % core; every block ≤ 0.6 ms static and under continuous automation of a point angle (bench script `tools/rcbitside_bench.py`, pattern `tools/freqphaser_bench.py`).
- Panorama motion (owner decision + S11): the per-point angle the engine uses moves toward the slider value by at most **20° per hop** (linear crossfade dip ≤ cos 10° = −0.13 dB); each hop that moves builds and commits a new kernel generation. Report the worst measured transition dip in the bench.
- Slider numbers are fixed by Task 1 and never renumbered.
- Harness slider changes land at the START of the block containing the sample: every `changes` sample in tests is a multiple of the block (512), e.g. 48128 = 94·512.
- No EQ, no diffuser, no drift, no narrowing (spec §3). CPU target ≤ 1 % per instance at 96 kHz (review estimate: ~2 FFTs of 2K per K samples per engine — realistic).

### Slider map (fixed)

| # | Name | Range / default |
|---|---|---|
| 1 | Width On | {Off,On}, 1 |
| 2 | Width Level (bit) | −12…0 step 0.05, −2.5 |
| 3 | Width Delay (ms) | 1…40 step 0.5, 15 |
| 4 | Width Polarity | {+,−}, 0 |
| 5 | Width Side HP (Hz) | {Off,150,300,500}, 0 |
| 6 | Width Side HP Type | {Causal,Linear}, 0 |
| 10 | Panorama On | {Off,On}, 0 |
| 11 | Panorama Level (bit) | −12…0 step 0.05, −2.5 |
| 12 | Panorama Curve | {Zones,Smooth}, 0 |
| 21,23,25,27,29 | P1…P5 Freq (Hz) | 20…20000, defaults 20, 400, 2000, 6000, 11000 |
| 22,24,26,28,30 | P1…P5 Angle (deg) | −180…180 step 1, defaults 25, 60, 120, 160, 180 |
| 40 | Low ITD On | {Off,On}, 0 |
| 41 | Low ITD Shift (ms) | −0.7…0.7 step 0.01, 0 (negative = image left) |
| 42 | Low ITD Crossover (Hz) | 200…1500 step 10, 1000 |
| 43 | Low ITD Mode | {Time,Phase}, 0 |

Point rules (S3, S6): points are sorted by frequency before use; equal frequencies are separated by 1 Hz (later slider wins the higher one); angle steps between neighbours take the shortest way in (−180, 180], and exactly ±180 goes through 0°.

Point semantics: **Zones** — point i holds its angle from its frequency up to the next point's frequency (so the defaults reproduce the round-3 listened lane exactly: borders 400/2000/6000/11000 Hz). **Smooth** — the points are knots of a monotone cubic in log-f, angle held outside. Default Zones = what Dima heard (my call; spec "Smooth preferred" is updated to match).

Presets (GUI buttons + `RCBitSide V1.0.rpl`): **ChatGPT map** = defaults; **±90 Air** = same freqs, angles +90, −90, +90, −90, +90, Zones.

## Review Focus

1. **Transport stopped / project reload** — pdc, kernels, D valid after `@init` with no audio (Task 1, Task 3).
2. **Kernel swap under automation or GUI drag** — no click, no race (Task 3 swap protocol + test).
3. **Sample-rate change 48k → 96k** — K, LAT, D, kernels recomputed in `@init` (tests at 44.1/48/96 k in Tasks 2–4).
4. **Already-stereo input** — S_in passes bit-exact (Task 2).
5. **Zone borders of a 180° swing, incl. low borders (100–150 Hz)** — no magnitude holes (Task 3, per-bin test).

---

### Task 1: Skeleton, slider map, harness, constant latency

**Files:** Create `JSFX/RCBitSide V1.0`, `tests/rcbitside_ysfx.py`, `tests/test_rcbitside_core.py`

**Interfaces:**
- Produces (EEL vars): `K`, `LAT`, `D`, `g_w`, `g_p`, `kern_gen`.
- Produces (Python `tests/rcbitside_ysfx.py`): `PLUGIN = Path("JSFX/RCBitSide V1.0")`; `run(sr, x, settings: dict[int, float], changes=((sample, slider, value), ...), block=512) -> (np.ndarray (2, n), JsfxHost)` — asserts every change sample is a multiple of `block`; `mono(sr, seconds, seed) -> (2, n)` (L == R: noise 0.1 + 220 Hz sine); `stereo(sr, seconds, seed)`; `needs_ysfx` marker. Mount `curve_probe` like `.codex_tmp/freqphaser-v1/tests/freqphaser_ysfx.py::_mount_curve_probe` but as top-level module `curve_probe` (no `tools` package here); root from env `RCB_YSFX_ROOT`, default the rcbitnova worktree.

- [ ] **Step 1: Failing tests** `tests/test_rcbitside_core.py`:
  - `test_compiles_and_has_slider_map`: every slider in the map reads its default.
  - `test_latency_constant_without_playback` (44100/48000/96000; never `play()`): `pdc_delay() == read_var("LAT") == 2.5*K`.
  - `test_all_parts_off_is_delayed_identity`: sliders 1,10,40 = 0; `stereo()` input → `y[:, LAT:] == x[:, :-LAT]` bit-exact.
- [ ] **Step 2: Run** `~/.venvs/madmom/bin/python -m pytest tests/test_rcbitside_core.py -v` → FAIL.
- [ ] **Step 3: Implement** sliders, `@init` K/LAT/page map/rings, `@slider` pdc + targets, `@sample` output law with `S_add = 0`.
- [ ] **Step 4: Run** → PASS. **Step 5: Commit** `feat(rcbitside): skeleton, slider map, constant latency`.

### Task 2: Part 1 — Width

**Files:** Modify `JSFX/RCBitSide V1.0`; Test `tests/test_rcbitside_width.py`

**Interfaces:** Consumes Task 1. Produces `S_width` in `S_add`.

- [ ] **Step 1: Failing tests:**
  - `test_mid_is_original` (44.1/48/96 k, {1:1}): Mid criterion.
  - `test_side_is_exact_delayed_copy` ({1:1,2:−2.5,3:15}): after 10 ms, `(y0−y1)/2 == 2**slider2 · x0[n−LAT−D]` within `2^-50·max`; `D == floor(0.015·sr + 0.5)`; also 5 ms at 44.1 k → D = 221.
  - `test_polarity_mirrors`: slider4=1 → negated Side.
  - `test_polarity_flip_ramped`: change slider4 at 48128 → Side passes through 0 linearly over `floor(0.005·sr+0.5)` samples (no step).
  - `test_level_grid_values`: slider2 = −3.05 → `read_var("g_w") == 2**read_var("slider2")` after the ramp.
  - `test_toggle_jump_ramped`: slider1 0→1 at 48128 → full gain reached exactly at 48128 + ramp length; max |ΔS| bounded as for a 5 ms ramp.
  - `test_stereo_input_side_passes`: `stereo()` input, Width off → output == delayed input bit-exact; Width on → `L − L_in[n−LAT] == S_width` and `R − R_in[n−LAT] == −S_width` exactly.
  - `test_delay_change_no_click` (S5): pure 220 Hz sine, slider3 15 → 20 at 48128 → Side equals the oracle of a 5 ms linear crossfade between the two taps (≤ 1e-9).
  - `test_side_hp` (both types, 150/300/500): Mid criterion holds; Side band energy below fc/2 ≤ −24 dB (Causal, 4th-order) / ≤ −40 dB (Linear) re HP Off; above 2·fc within ±0.1 dB of `2^bits·M[n−D]`; HP Off is bit-identical to no HP.
- Side HP implementation: **Causal** = Linkwitz-Riley 4th-order high-pass (two cascaded Butterworth biquads) on M feeding the Width delay ring; **Linear** = linear-phase high-pass `δ[K/2] − LP_fc` as an extra spectral product of the M engine (Task 3), its output (aligned to LAT) written to a ring read with delay D. Switching HP crossfades 5 ms.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** (HP Linear needs Task 3's engine: implement Causal here, Linear in Task 3, keep `test_side_hp[Linear]` xfail until then) `s_w = g_w · HP{M}[n−LAT−D]` where `g_w` ramps linearly to `target = On ? (pol ? −1 : 1)·2^bits : 0` over the ramp, then snaps to the exact target. **Step 4:** PASS. **Step 5: Commit** `feat(rcbitside): part 1 Width`.

### Task 3: Part 2 — Panorama engine, kernels, swap protocol

**Files:** Create `tools/rcbitside_oracle.py`, `tests/test_rcbitside_oracle.py`, `tests/test_rcbitside_panorama.py`; Modify `JSFX/RCBitSide V1.0`

**Interfaces:**
- Python: `phase_curve(freqs_hz, points: list[tuple[float, float]], curve: str, sr: int, K: int) -> np.ndarray` (degrees); `pan_kernel(sr, points, curve) -> np.ndarray`; `ipd_kernel(sr, tau_ms, fc) -> np.ndarray`; `side_from_mid(m, kernel) -> np.ndarray` (direct convolution, output n aligned to kernel centre K/2). Kernels: real, length K, centred at K/2, first tap 0, periodic Blackman (`np.blackman(K+1)[:K]`).
- EEL (instance-based from the start, Task 4 reuses it): `eng.init(base, in_ring)` (base = 65536-aligned slot set), `eng.stage(spectrum_slot)`, `eng.sample(x) -> y` (overlap-add, hop K, FFT 2K; at hop boundary commits a staged kernel). One engine on M with TWO spectral products (pan, ipd) and two outputs; `kern_gen` increments per committed rebuild.
- Curve rules:
  - Zones: angle constant per zone; across each border φ moves over a raised-cosine (in log f) transition with GEOMETRIC edges `f_lo = (−W + √(W² + 4 f_b²))/2`, `f_hi = f_lo + W` (so `f_lo·f_hi = f_b²`, S2), `W_Hz = max(f_b·(2^(1/12) − 2^(−1/12)), (|Δφ|/180)·16·sr/K)` — angle- and kernel-aware (a 180° swing needs ≈ 375 Hz at sr/K ≈ 23.4 Hz; a fixed 1/6 octave left −7 dB holes).
  - Smooth: PCHIP through (log f, φ), held outside.
  - Pan spectrum `H_pan = e^{jφ(f)}` (0 < f < Ny), DC `= cos φ(0)`, Nyquist `= cos φ(Ny)`.
  - IPD spectrum `H_ipd = −j·sign(τ)·a` below fc, raised-cosine fade over 1/3 octave above fc, DC and Nyquist bins forced to 0; `a = min(1, tan(π·500·|τ|/1000))` with τ in ms (τ = 0.5 → a = 1, IPD 90°). Sign: τ > 0 → L lags → image right, same as Time mode (review M1).
  - Gains: `S_pan = g_p · y_pan` (`g_p` 5 ms ramp, Panorama On gate); `S_ipd = y_ipd` gated by (Low ITD On AND Mode = Phase) with a 5 ms ramp. Pan level is never inside the kernel.
- Swap protocol (review M2): keep the previous input block spectrum `X_prev`; when a staged kernel is committed at a hop boundary, compute the new path as `Hnew·X_prev` tail + `Hnew·X_cur` and crossfade old→new linearly over that one hop. Staging is written by `@slider` and by GUI writers; `@sample` only commits.

- [ ] **Step 1: Oracle tests** `tests/test_rcbitside_oracle.py`:
  - `test_zones_hold_angle`: defaults; φ(300)=25 (P1 zone 20–400 Hz); φ(1000)=60; φ(3500)=120; φ(8000)=160; φ(18000)=180; φ(20)=25 (all exact, away from transitions).
  - `test_zones_border_geometric`: φ(400) = 42.5 ± 0.01; φ at `f_lo`/`f_hi` and beyond exactly 25 / 60; strictly inside at `√(f_lo·400)`; for (120 Hz, 180° step) `f_lo` > 20 Hz.
  - `test_unsorted_points` / `test_duplicate_freq` (S3): shuffled slider order gives the same kernel as sorted; two points at 1000 Hz give finite output equal to points at 1000/1001 Hz.
  - `test_angle_wrap` (S6): 170 → −170 steps by 20° through 180, not through 0.
  - `test_kernel_unity_per_bin` (48 k and 96 k; ChatGPT, ±90 Air, Smooth ±90): `|rfft(kernel, 8K)|` within ±0.5 dB per bin 100 Hz–16 kHz; within ±0.1 dB for ChatGPT (all |Δφ| ≤ 40°).
  - `test_low_border_no_hole`: points (20,+90),(120,−90),(2000,+90),(6000,−90),(11000,+90) → per bin within ±0.5 dB from 100 Hz (S12: DC region excluded).
  - `test_ipd_kernel`: τ = 0.5 → at 300 Hz phase of `H_ipd` = −90° (τ>0), |H| = 1 ± 0.05; DC bin 0.
- [ ] **Step 2–4:** FAIL → implement oracle → PASS; commit `feat(rcbitside): kernel oracle`.
- [ ] **Step 5: JSFX tests** `tests/test_rcbitside_panorama.py`:
  - `test_jsfx_matches_oracle` (48 k, 96 k; ChatGPT, ±90 Air; Width off; {10:1}): Side after 3·LAT equals `2**slider11 · side_from_mid(x0, pan_kernel(...))` shifted by LAT, error ≤ 1e-9·max|x|.
  - `test_mid_untouched_with_panorama`: Mid criterion.
  - `test_valid_without_playback`: never `play()` → `kern_gen ≥ 1`.
  - `test_point_change_smooth` (S9, S11): pure sine at a P3-zone frequency, P3 Angle 120 → −90 at 96256 → the engine angle moves ≤ 20° per hop (`kern_gen` +1 per moving hop, 11 hops for 210° → shortest way 150° = 8 hops), Side equals the oracle of hop-wise linear kernel crossfades (≤ 1e-9), worst envelope dip ≥ −0.15 dB.
  - `test_staged_build_no_spike`: `tools/rcbitside_bench.py --check` (worst block ≤ 0.6 ms at 96 k / 128 under continuous P3 automation; neutral avg ≤ 0.3 %).
  - `test_idle_engine_switch_on`: Panorama off for 5 s (engine idle: no FFT counted via a debug counter var), then on at a block boundary → output equals the oracle from the first committed hop.
  - `test_unrelated_slider_no_rebuild`: automate slider2 → `kern_gen` unchanged.
  - `test_width_and_panorama_add`: both on → Side == sum of each alone (≤ 1e-9).
- [ ] **Step 6–8:** FAIL → implement engine with D1–D4 (read Freqphaser 1.4 sections D1–D4 and its `@block`/`@sample` code first) + angle-step motion + Linear Side HP product → PASS (incl. Task 2's `test_side_hp[Linear]`). **Step 9: Commit** `feat(rcbitside): part 2 Panorama engine (distributed, staged)`.

### Task 4: Part 3 — Low ITD (Time and Phase)

**Files:** Modify `JSFX/RCBitSide V1.0`, `tools/rcbitside_oracle.py`; Test `tests/test_rcbitside_itd.py`

**Interfaces:** Consumes the engine (`eng.init` with a second slot set), `ipd_kernel`. Produces `lowpass_kernel(sr, fc) -> np.ndarray` (linear phase, length K, centred K/2, Kaiser β = 10 windowed sinc (S8), −6 dB at fc).

- Time mode (review M4, decided): the low-pass runs on BOTH input channels always (`lpL`, `lpR`, one engine instance, two products). τ > 0 delays L, τ < 0 delays R: `X_out += lpX[n − d] − lpX[n]` (both aligned to LAT), `d = floor(|τ|·srate/1000 + 0.5)`. The Width/Panorama Side is NOT shifted (part 3 acts on the input's low band; latency stays LAT). A change of d or of τ's sign crossfades old/new term over 5 ms. τ = 0 → exact identity.
- Phase mode: `S_ipd` from Task 3 (needs Low ITD On; independent of Panorama On/level).

- [ ] **Step 1: Failing tests:**
  - `test_time_zero_is_identity`: {40:1, 41:0} → bit-exact delayed identity.
  - `test_time_shift_lag` (96 k, τ = +0.5): with `np.correlate(Llow, Rlow, "full")` the peak says L lags R by 48 samples; > 3 kHz part of L vs input ≤ −80 dB.
  - `test_time_mono_comb`: τ = 0.5 ms → mono sum gain at 250/500 Hz = `2·|cos(π f τ)|` ± 0.3 dB (−0.69 / −3.01 dB re 2).
  - `test_time_tau_change_no_click`: τ 0.2 → −0.3 at 96256 → no step beyond the 5 ms crossfade bound.
  - `test_phase_mode_mid_exact_and_direction`: {40:1, 41:0.5, 43:1}, Panorama off → Mid criterion; at 300 Hz L lags R by 90° ± 3°; τ = −0.5 → L leads.
  - `test_itd_respects_srate`: τ = 0.5 at 44.1 k → d = 22.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(rcbitside): part 3 Low ITD`.

### Task 5: Meters

**Files:** Modify `JSFX/RCBitSide V1.0`; Test `tests/test_rcbitside_meters.py`

**Interfaces:** EEL vars `m_sm_db` = 10·log10(⟨S²⟩/⟨M²⟩), `m_stmono_db` = 10·log10(⟨L²+R²⟩/(2⟨M²⟩)), `m_corr` = ⟨LR⟩/√(⟨L²⟩⟨R²⟩), `m_mono_exact` (1 unless Low ITD On AND Time mode AND d > 0), `m_comb_notch_hz` = 1000/(2·|τ_ms|) and `m_comb_500_db` = 20·log10(|cos(π·500·τ_ms/1000)|) (S7; τ = 0.7 → −6.86 dB) when Time mode is active. One-pole averages, 300 ms.

- [ ] **Step 1: Failing tests** (Width −2.5 bit, `mono()`, after 2 s): `m_sm_db` = −15.05 ± 0.3; `m_stmono_db` = 0.134 ± 0.03; `m_corr` = (1−2^-5)/(1+2^-5) ± 0.01; `m_mono_exact` = 1; Phase mode → 1; Time τ = 0.7 → 0 and `m_comb_notch_hz` = 714 ± 1.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(rcbitside): meters`.

### Task 6: GUI — frontal arc, sliders, presets ("make it beautiful")

**Files:** Modify `JSFX/RCBitSide V1.0` (`@gfx`); Create `RCBitSide V1.0.rpl`; Test `tests/test_rcbitside_gui.py`

**Interfaces:** Consumes slider numbers, meter vars, staging protocol (Task 3). Read the `reaper-jsfx-ui` skill first.

Layout (spec §6): three section headers with checkboxes; centre a frontal head with an arc left–top–right; five draggable glowing points coloured by frequency (warm low → cold high); arc position = angle (0° left end, 90° top, 180° right end; negative angles drawn mirrored on an inner arc); the φ(f) curve drawn under the arc; Low ITD arrow left/right of the head with τ in ms and, in Time mode, the mono-notch readout; meter strip with a "MONO = ORIGINAL" lamp; preset buttons.

- [ ] **Step 1: Failing tests** (`gfx_open(900, 560)`, `gfx_frame`, `click`):
  - `test_gfx_draws`: one frame, no errors.
  - `test_drag_point_moves_sound`: drag P3 to the top of the arc over several frames → slider26 follows each frame (in `automations()`, no `request_slider()`); `@gfx` never touches kernel memory (assert kernel arrays unchanged between frames until the next `@block`); the engine angle follows within the 20°/hop limit while dragging.
  - `test_section_checkbox_toggles`: click Width header → slider1 flips, in `automations()`.
  - `test_preset_button`: "±90 Air" → angles +90, −90, +90, −90, +90; after next hop `kern_gen` +1 exactly once.
- [ ] **Step 2–4:** FAIL → implement → PASS. **Step 5: Commit** `feat(rcbitside): GUI arc, presets`.

### Task 7: Install, live verification, Polish manual

**Files:** Create `JSFX/RCBitSide V1.0 - instrukcja (PL).md`

- [ ] **Step 1:** Copy `JSFX/RCBitSide V1.0` to `~/Library/Application Support/REAPER/Effects/RCBitSide V1.0`.
- [ ] **Step 2 (live, hibiki, one labelled request, after a saved copy `…_v7_rcbitside.RPP`):** new track with a copy of the Agata Spring item (original track untouched), RCBitSide as track FX, Width on −2.5 bit 15 ms; render time selection 32-bit float to the scratchpad.
- [ ] **Step 3:** Python check of renders: Mid vs source within float32 rounding (except item-edge fades); Side == 2^-2.5·x[n−D]; repeat with Panorama ChatGPT map (per-band Side/Mid within 1 dB of the round-3 Freqphaser lane) and Low ITD Time τ = 0.5 (mono comb as predicted).
- [ ] **Step 3b (S10):** live PDC: stop → start → render without manual shift; Mid null vs source.
- [ ] **Step 4 (needs Dima):** Performance Meter at 96 kHz with many instances, all parts on, automated angle → no spikes; GUI look; blind acceptance (Deep Review Q3/V5): helper switches, levels matched, hidden reference = round-3 lane, separate scales width / lateral shift / timbre, speakers and headphones as separate series. Note: Mid-null proves the mono sum, not zero stereo colouration.
- [ ] **Step 5:** Polish manual (pattern `Freqphaser 1.2 - instrukcja (PL).md`): purpose, three parts, mono rule, presets, τ = 0.7 ms → 714 Hz mono-notch warning.
- [ ] **Step 6: Commit** `docs(rcbitside): live verification, Polish manual`. Publishing to `gorelik11/JSFX` only after Dima's ear approval.
