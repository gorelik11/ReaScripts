# RCBitSide V1.0 — user manual

RCBitSide is a JSFX plugin for REAPER that turns **one mono track** into stereo — for
example a spring reverb recorded through a single cable. It works by one rule: **the Mid stays
the original**. The plugin changes nothing in what you hear in mono — it only adds a **Side**
signal (the difference between left and right). So when the mix is summed to mono (phone,
radio, PA) you get exactly what you recorded: no comb filter, no change of tone.

The two exceptions are clearly marked below: **Low ITD in Time mode** and a **one-sided
Shelf** (Mirror Off). Both change the mono sum a little, and the plugin tells you when that
happens.

Author: Dima Gorelik, 2026. Licence: GPL v3.

---

## 1. Installation

1. Copy the files `RCBitSide V1.0` and `RCBitSide V1.0.rpl` (presets) into REAPER's effects
   folder: `Options → Show REAPER resource path…` → folder `Effects` (any subfolder is fine).
2. In the FX browser, right-click and choose **Rescan**.
3. Add **JS: RCBitSide V1.0** to the track with the mono recording.

The plugin has 2 inputs and 2 outputs. On a mono track REAPER feeds the same signal into both
inputs — that is how it should be.

The whole interface is the plugin window. REAPER's standard slider panel is hidden; all
parameters are still available for automation (envelopes) and in the FX parameter list.

---

## 2. How it works

### Levels in bits

Like the rest of the RCBit family (e.g. RCBitRangeGain), levels are set in **bits**:
gain = 2^bits, in steps of 0.05 bit.

- −1 bit = half the amplitude (−6 dB),
- −2.5 bit ≈ −15 dB (the default),
- **0 bit = the Side is as loud as the original.** This is the extreme: the correlation
  between left and right drops to 0 (as wide as it gets).

**Width Level** and **Panorama Level** are the same kind of control: each says how much Side
its part adds. When several parts are on, their Side signals **add up**.

### The formula

The output is computed like this:

- **L** = input L + S
- **R** = input R − S

so (L + R) / 2 is always the original. All the work happens in S. If the input is already
stereo, its own Side passes through untouched and S is added to it.

Stereo is slightly louder than mono, by 10·log10(1 + S²/M²). At the default −2.5 bit that is
only **+0.13 dB** — the width is "effective, not loud".

### Latency

The plugin has a fixed latency (about 107 ms at 48 kHz and 96 kHz — 2.5 FFT blocks; about
116 ms at 44.1 kHz), which REAPER compensates automatically (PDC). The latency does not change
when you switch parts on or off. The plugin is made for production and mixing, not for live
monitoring.

### CPU

Very low: about 0.2 % per instance in REAPER's Performance Meter when the parts are off or
neutral. Each part costs CPU only while it is on.

---

## 3. The four parts

Each part has its own switch (checkbox in the section header). A part that is off uses no
CPU. All switching is smooth (5 ms), without clicks.

### Part 1 — Width

S = an exact, delayed copy of the original. This is classic pseudo-stereo (the Haas effect,
with inverted polarity on one side) — but only in the Side, so mono does not change.

| Control | What it does |
|---|---|
| **Width On** | Turns the part on. |
| **Level (bit)** | Side level, −12 to 0 bit, step 0.05. Default −2.5. |
| **Delay (ms)** | Delay of the copy, 1–40 ms, step 0.5. Default **15 ms** (chosen by ear). Above 192 kHz the maximum is about 32 ms. |
| **Polarity** | + or −: swaps the sides of the image. |
| **Taps** | **1** — one delayed copy (a regular comb in each channel). **2** — a second copy at Delay × 1.58 (e.g. 15 → 23.8 ms), mixed 0.6 / 0.4 at the same overall level: the comb becomes irregular and less tonal, the spread smoother (the idea of NULL Spread). Mono stays exact. |
| **Side HP** | High-pass filter (removes the lows) on the Side only: Off, 150, 300, 500 Hz. It takes the bass out of the Side, i.e. "brings back the centre" — the bass stays mono, the width starts from the mid range up. |
| **HP Type** | **Causal** — a classic Linkwitz-Riley filter, 24 dB/octave; **Linear** — a linear-phase filter (no phase shift), very steep. |

On a spring, the delayed copy can lean the bass slightly to one side (the spring resonates).
If the bass "drifts" sideways, turn on Side HP 150 or 300 Hz.

### Part 2 — Panorama (psychoacoustic phase map)

S = the Mid shifted in phase, with a different angle for every frequency range. The angle
decides where you hear that range.

**Two ingredients.** At every frequency the angle on the arc mixes two things:

- **"space"** — near **±90°**: the Side reaches both ears equally. You hear width, air,
  "above the head", but no lean to either side;
- **"pan"** — near **0° (left)** or **180° (right)**: one ear gets louder, the other quieter.
  This is a real, measurable lean — like a pan knob, separately for each frequency.

Angles in between mix both ingredients (e.g. 45° = some space plus some lean to the left).

Five points P1–P5 (frequency + angle). In **Zones** mode each point holds its angle from its
own frequency up to the next point (the transitions are smooth). In **Smooth** mode the angle
glides continuously through the points.

| Control | What it does |
|---|---|
| **Panorama On** | Turns the part on. |
| **Level (bit)** | Side level of this part, −12 to 0 bit, step 0.05. Default −2.5. Scales both ingredients (the whole width). |
| **Curve** | Zones or Smooth. |
| **Center (%)** | Reduces only the **pan** ingredient, equally at all frequencies (0–100 %, default 100). **100 %** = as the map says; **0 %** = no lean at all, only space (the BALANCE meter shows 0). Note: points near 0°/180° are almost pure pan, so at 0 % little width remains there. Mono and CPU are unchanged. |
| **Max tilt (dB)** | A **limiter on the pan ingredient**, per frequency, 0–12 dB (0 = Off). It touches only the frequencies where the L/R level difference would exceed X dB, and brings them down exactly to X. Where the lean is already smaller it does nothing — the width stays maximal. |
| **Low cut** | Off / 150 / 300 / 500 Hz. Removes the Panorama Side below the frequency (gentle 24 dB/oct shape, −6 dB at the frequency, no phase shift) — the bass stays mono, without lean and without phasey width. Costs no CPU. Width has its own Side HP. |
| **Compensation** | One checkbox that switches Center and Max tilt off together, for A/B comparison. Off = as if Center were 100 % and Max tilt Off, but your values are kept. The switch is smooth. Default On. |
| **P1…P5 Freq / Angle** | The points of the map (frequency 20–20000 Hz, angle −180…+180°). |

**Why Center and Max tilt exist.** With an extreme Level (0 bit) and Center 100 %, at 0° or
180° one channel gets **+6 dB** while the other **cancels completely** — on one side it can
look like a high shelf or even a low-pass filter. That is not a bug, it is physics: the Side
is as loud as the original and is added on one side and subtracted on the other. Center and
Max tilt fix it. At ±90° and 0 bit both channels just get +3 dB, without a lean. At −2.5 bit
the lean is at most **+1.4 / −1.7 dB**.

(For the curious: in every frequency band L = 1 + g·(c·cos φ + j·sin φ) and R = 1 − g·(…),
where g = 2^Level and c = Center. The term sin φ is the "space" ingredient, c·cos φ is "pan".)

**In the window:**

- drag a point along the arc above the head — changes its **angle**;
- mouse wheel over a point — changes its **frequency** (Shift + wheel: angle in 1° steps);
- in the **Points** list you can drag or wheel any value;
- the **φ(f) | L/R** buttons switch the plot: **φ(f)** shows the angle across frequency;
  **L/R** shows the level of each channel per frequency relative to the original — i.e. where
  the picture really leans. When Max tilt is on, the allowed band (|L − R| ≤ X dB) is drawn
  as a shaded strip.

Presets (the **Presets ▾** menu at the top of the window; they change only the Panorama map —
points and curve). All use 20/400/2000/6000/11000 Hz. Angles are on the arc (0° = left,
90° = centre/space, 180° = right). In the side positions the bass stays near 90° (no lean) and the
lean grows toward the highs — the way head shadow works: the head blocks high frequencies, not low ones.

| Preset | Curve | Angles | Where you hear it |
|---|---|---|---|
| **Front** | Smooth | 90/80/100/85/95 | wide phantom centre, in front |
| **Overhead (±90 Air)** | Zones | +90/−90/+90/−90/+90 | centred, "above the head", airy |
| **Left 45°** | Smooth | 90/75/55/40/35 | front-left |
| **Right 45°** | Smooth | 90/105/125/140/145 | front-right |
| **Left ear** | Smooth | 80/55/25/10/5 | hard left, at the ear |
| **Right ear** | Smooth | 100/125/155/170/175 | hard right, at the ear |
| **Stage spread** | Zones | 90/60/120/40/140 | bands spread across a stage |
| **ChatGPT map** | Zones | 25/60/120/160/180 | lows left, highs right (default) |

At the default Level (−2.5 bit) the real L/R difference of the side positions is small — from about
+0.3 dB at 100 Hz up to +2.5 dB (45°) or +3 dB (ear) at 12 kHz; the rest of the effect is phase.

Moving the points is **audible immediately** and can be automated. The plugin changes the
phase of every band by at most 20° per processing block (about 43 ms), so every move — angle,
frequency (also via a neighbouring point), Zones↔Smooth, Center — glides: the momentary level
dip is at most 0.13 dB. A big change (e.g. a new preset) takes up to about 0.4 s.

### Part 3 — Low ITD (shifting the bass)

ITD = interaural time difference, the tiny delay between the two ears that tells the brain
where a low sound comes from. This part shifts the low range (below the crossover, default
1000 Hz) in time or in phase between the channels. Negative values move the image left,
positive values right. The range is ±0.7 ms (the natural difference between the ears).

| Control | What it does |
|---|---|
| **Low ITD On** | Turns the part on. |
| **Shift (ms)** | The shift, −0.7 … +0.7 ms, step 0.01. In **Phase** mode the window shows the resulting phase difference between the channels (**IPD**, in degrees, at 500 Hz), e.g. 0.37 ms ≈ 67°. |
| **Crossover (Hz)** | Upper limit of the shifted lows, 200–1500 Hz. |
| **Mode** | **Time** or **Phase** (see below). |

- **Phase** — a phase shift in the Side; mono **stays the original**. The safe choice.
- **Time** — a real delay of the low band on one side (like a chain with Time Adjustment
  Delay). Sounds natural, but **mono gets a comb filter** in the lows:

> **Warning:** at 0.7 ms the mono notch falls at **714 Hz**, and at 500 Hz the bass is
> **6.9 dB** quieter in mono. At 0.5 ms: −3 dB at 500 Hz. The window shows this live.
> When mono matters, use Phase mode.

### Part 4 — Shelf (head shadow, "air")

A static high-shelf filter (the same one as in RCBitNova: TPT-SVF), in a mono-safe version.
"Head shadow": the ear further from a sound hears less treble, because the head is in the way
— a strong cue for direction.

| Control | What it does |
|---|---|
| **Shelf On** | Turns the part on (smoothly, 5 ms). When off it is not computed at all. |
| **Placement** | **Side** — the shelf works on the whole Side (a darker or brighter width). **Left / Right** — the channel that gets the shelf. |
| **Mirror** | Only for Left/Right. **On** (default): the other ear gets the mirror image (2 − gain), so L + R stays exactly the original. **Off**: the other channel is left untouched — a gentle treble cut on one side only; mono changes slightly and the MONO = ORIGINAL lamp goes off. |
| **Freq (Hz)** | Shelf frequency, 500–16000 Hz, default 3000 (head shadow: 1.5–4 kHz). |
| **Q** | 0.1–2, default 0.707 (no bump). |
| **Macro / Micro / Bit Ratio** | Gain as in RCBitNova: gain = 2^((Macro + Micro/100) × Ratio). Macro −4…+4 bit, Micro −100…+100 % of a bit, Bit Ratio 0–3. Negative = cut. |

Example: Right, Mirror On, −0.5 bit at 3 kHz → the right ear is 3 dB darker, the left about
2.3 dB brighter — the image moves left and mono does not change. A gain of +1 bit with Mirror
On means the far ear loses the treble completely.

Tip for head shadow: Left or Right, 1.5–4 kHz, −0.5 bit.

---

## 4. Meters

| Meter | Meaning |
|---|---|
| **BALANCE** | Which channel is louder, ±3 dB (to the left = L louder). This is the real lean of the picture. |
| **CORRELATION** | L/R correlation, −1 … +1: 1 = mono, 0 = completely wide, below 0 — watch the phase. |
| **Side / Mid** | Side level relative to Mid (dB). −15 dB = the default width. |
| **Stereo vs mono** | How much louder the stereo is than mono (dB). |
| **MONO = ORIGINAL** | Lit when the mono sum is exactly the original (always, except Low ITD in Time mode and a one-sided Shelf with Mirror Off). |
| **MONO** (button) | Plays (L+R)/2 on both outputs — a mono-compatibility check without leaving the plugin. The meters keep measuring the stereo. |

---

## 5. Quick start for a mono spring

1. Width On, Level −2.5 bit, Delay 15 ms — this already works.
2. If the bass drifts sideways: Side HP 150 or 300 Hz (Width) and Low cut (Panorama).
3. For a more "open" picture: Panorama On, a preset from **Presets ▾** (e.g. **Front** or **Overhead**), level −2.5
   bit; the two parts add up.
4. Bass to one side: Low ITD, **Phase** mode, e.g. −0.5 ms (left).
5. If the picture really leans to one side (BALANCE ≠ 0): lower **Center** or set **Max tilt**
   in Panorama.
6. Head shadow: Shelf, Left or Right, about 3 kHz, −0.5 bit (Mirror Off = only a gentle cut on
   one side).
7. Check mono with the plugin's **MONO** button: it should sound like the original.

---

## 6. Troubleshooting

| Symptom | What to do |
|---|---|
| **Correlation near 0**, the sound feels hollow or "outside the head" | Level is too high. Go back towards −2.5 bit (or lower); remember that Width and Panorama add up. |
| **The picture leans** to one side (BALANCE ≠ 0) | Panorama: lower **Center** or set **Max tilt** (e.g. 1–2 dB). Check with Compensation On/Off. |
| **One channel looks like a shelf / low-pass** in the L/R view | Extreme Level with points near 0°/180°. Use Center or Max tilt, or a lower Level. |
| **The bass leans** | Width: Side HP 150 or 300 Hz. Panorama: **Low cut** 150 or 300 Hz. Low ITD: smaller Shift. |
| **Does it still work in mono?** | Press **MONO**. If the MONO = ORIGINAL lamp is off, the cause is Low ITD in Time mode or a Shelf with Mirror Off — the window says which. |

RCBitSide only widens. To narrow material that is already stereo, use Freqphaser.
