# SSB Speech Lab 4.5.7 — clean inactivity shutdown (2026-11-15)

The 4.5.6 inactivity shutdown printed the correct line and released the audio
devices, but the process exited 1 with CPython's
`Fatal Python error: _enter_buffered_busy`. HTTP request threads are daemon
threads and were still writing request log lines to `stderr` while the
interpreter finalized.

- Shutdown now disables HTTP request logging, stops the voice/capture/recorder
  services, calls `shutdown()` and `server_close()` on both listeners, flushes
  `stdout`/`stderr`, and exits with status 0.
- Verified on a test listener with `SSB_LAB_INACTIVE_TIMEOUT=3`: two active
  heartbeats, no further heartbeat, process exits 0, no traceback.

## Passband drag (same version)

- Dragging the highlighted passband in the spectrum shifts the lower and upper
  cutoffs together, preserving the selected width. The drag uses pointer
  capture, works with mouse and touch, clamps to 80–3800 Hz, and forwards the
  new band to the remote page when applicable.
- Verified in a headless browser with a real pointer drag: 125–3125 Hz
  (centre 1630 Hz) moved to 656–3656 Hz (centre 2160 Hz), width unchanged at
  3000 Hz, no console errors.

## Inactivity lease is ten minutes (same version)

- The browser-activity watchdog default is now 600 s (ten minutes).
  `SSB_LAB_INACTIVE_TIMEOUT` overrides it (minimum 5 s).
- An unfocused browser still releases the microphone immediately, but the app
  keeps serving for ten minutes before releasing devices and exiting 0.
- Verified with a 5 s override: active heartbeat, then `{"active":false}`;
  the process exited 0 after the lease expired.

## Selected bandpass preset stays highlighted (same version)

- Preset buttons now carry their bandwidth and are marked from the current
  low/high cutoffs, not only from the click that set them.
- Dragging the passband or changing a cutoff recomputes the highlight; the
  matching preset stays `primary` and `aria-pressed="true"`.
- Verified in a headless browser: 3.0 kHz stayed highlighted after a drag;
  clicking 2.4 kHz moved the highlight to 2.4 kHz with no console errors.

## Furnace comb and interference controls (same version)

- The interference quick switch is now twice the width of the impulse-blanking
  switch and contains two checkmark sub-switches: **Solar comb** and
  **Furnace comb**. The old standalone solar-tracking button is gone.
- `ssb/interference/furnace_comb.js` tracks dense, drifting furnace lines from
  the live analyser, keeps up to 48 notches, and feeds the existing notch
  stage. The advanced interference panel has the matching furnace checkbox and
  status.
- Python prototype `data/other/furnace_comb.py` was run on both furnace files:
  - `Furnace 12.24.wav`: 62.6 s, 202,333 tooth detections, median width
    46.9 Hz, median depth 6.26 dB; output RMS fell from -42.3 to -46.6 dBFS.
  - `Furnace_2026-11-15_15-01-25_AF(1).wav`: 50.2 s, 160,293 detections,
    median width 46.9 Hz, median depth 6.21 dB; output RMS fell from -28.3 to
    -32.2 dBFS.
- Live browser checks: both furnace files produced `Furnace comb: 48 tracked
  lines`; `LiveAudio_solar.wav` locked the existing solar tracker at 43 lines
  on a 60.0 Hz lattice. Toggling interference off clears both comb selections;
  turning it back on does not silently re-enable either one.
- Additional solar check: `Solar 12.22.wav` locked at 42 lines on the 60.0 Hz
  lattice (29 observed, 13 held). With solar and furnace both enabled during
  playback, both trackers reported locks and the merged notch set was capped
  at 48, with no console errors.
- Listening evidence and the consolidated test note:
  `experiments/furnace-solar-comb-20261115/` (app A/B 6 s captures, prototype
  comb outputs for both recordings, detector summaries).

## Furnace tracking correction, file recording, default 3 kHz

- Furnace lines drift substantially between 100 ms analyser scans: measured
  nearest-line motion was 15.6 Hz median, 62.5 Hz p90 and 93.75 Hz maximum in
  the 16 ms prototype frames. The previous JS tracker associated lines within
  only 12 Hz and required three hits, so it lost wandering teeth.
- The live tracker now rebuilds its notch set from every analyser scan using
  the prototype's local median floor, 4 dB depth, 60 Hz maximum width and
  20 Hz separation. It no longer waits for a stable track; this follows the
  wander instead of holding stale frequencies. Both furnace files report 48
  tracked lines.
- The record button is visible for file playback. It captures the final
  processed output after the matching limiter and downloads a 16-bit 48 kHz
  WAV. Verified with a 13.2 s download (`soundfile` read it back as 48 kHz).
- Startup now forces the standard 3.0 kHz band (125-3125 Hz) and selects the
  3.0 kHz preset even when a saved session had a different centre/width.

## Stateless furnace detection

- Removed the furnace tracker's persistent state entirely. `update()` now keeps
  only a status string and returns notches computed from the current analyser
  frame; no track list, hit count, miss count or held frequencies survive
  between scans. Verified `Object.keys(live.furnaceTracker)` is `['status']`.
- Solar and furnace notches are overlaid when both checkmarks are active.
- Both furnace recordings still produce 48 per-frame lines.

## Furnace cadence: 33 ms, short analyser

- Contest mode felt better because the furnace detector still ran from the
  100 ms live scan and the 32768-bin solar analyser. That window is about
  0.68 s long, so it averages away the wander the prototype sees in 64 ms.
- Furnace now has its own 4096-bin analyser (85 ms window, smoothing 0.2) and
  a 33 ms scan timer. The notch set updates about 30 times per second; the
  status/spectrum redraw stays at about 10 Hz.
- Solar still uses its 32768-bin analyser and 100 ms scan, then overlays its
  notches on the current furnace set.
- Both furnace files run through the new path; per-frame output is typically
  16-21 lines with the shorter window. No page errors after reload.

## Furnace cadence tuning and prediction test

Offline coverage test: for each frame, how often the previous frame's notch
set (FWHM + 4 Hz) covers the current detected teeth, using the prototype's
detection on both furnace recordings resampled to 48 kHz.

| FFT | hop | coverage |
|---:|---:|---:|
| 4096 | 100 ms | 0.728 |
| 4096 | 33 ms | 0.806 |
| 4096 | 16 ms | 0.841 |
| 4096 | 8 ms | 0.890 |

- Shortening the hop improves tracking monotonically. 8 ms was chosen: it is
  the best tested practical setting and keeps the 85 ms FFT window close to the
  Python prototype's 64 ms. The UI redraw remains about 10 Hz.
- Short-term velocity prediction was tested with the same metric and made
  coverage worse (0.841 -> 0.822 at 16 ms, 0.806 -> 0.779 at 33 ms), so it was
  not added. Furnace detection remains stateless per frame.
- Both furnace recordings run at 8 ms with no page errors; the notch set
  updates at about 125 Hz.

## File and live source parity

- Live capture and file playback now enter the receiver through one helper,
  `attachProcessingSource(source)`. It connects the source to the selected
  engine (conventional `frontNode -> node -> outputNode`, or `neuralNode`) and
  to the raw, solar and furnace analysers. The duplicated wiring in the USB
  and file paths is gone, so a furnace test on a file exercises exactly the
  live chain after IF demodulation.
- File A/B test with the app's own Record button (`Furnace 12.24.wav`, start at
  8 s, 6 s captures, furnace off vs on, level matching off, 800 Hz protection
  on): 800–3000 Hz fell **4.77 dB**; 120–800 Hz moved **+0.02 dB**. The notch
  set reached 48 lines and the 800 Hz band was untouched, as intended.
- The earlier `furnace_speech_0dB_app_furnace.wav` feedback capture does not
  show that attenuation; it was recorded before this parity check and is not
  evidence about the current path.

### Why the comb was inaudible

- The automatic output level matcher in `showLiveMeters()` ignored the
  **RMS restoration** checkbox and boosted the output whenever probable speech
  was active with less than 12 dB suppression.  On the 0 dB furnace mix,
  `suppression_db` stayed at 2–3 dB, so the matcher raised the output gain by
  roughly the amount the notches had removed and put the interference back.
  Notch markers and line counts were correct; the audible output was not.
- The matcher now follows the checkbox and is disabled while either comb is
  enabled: interference removed by the notches is not restored by output gain,
  and the downstream noise filters receive the already-notched signal.
- Furnace notch width now covers the measured FWHM with a biquad (2×FWHM + 4
  Hz) instead of only the peak; the dense-notch merge cap is 20 Hz so wider
  notches do not collapse the comb.
- A/B files recorded through the app's own Record button with noise filtering
  off and solar comb off: `app_fix_off.wav` / `app_fix_on.wav`.  120–800 Hz
  moved +0.11 dB; 800–3000 Hz fell **4.00 dB**; total level fell 2.01 dB.
  Previously the matcher made the "on" capture louder than "off".

## Receiver UI and band edges (same version)

- The interference cluster has a third **General** subswitch. It is an
  indicator, not an independent toggle: it is on exactly when interference
  suppression is on.
- Furnace comb has a small **filter 0–800 Hz too** check, unchecked by
  default. Off: the tracker starts at 800 Hz. On: it starts at 120 Hz (SSB) or
  200 Hz (data). Enabling Furnace comb also forces the interference stage on.
- SSB presets are edge-based with a hard 3 kHz ceiling:
  2.0 kHz = 500–2500, 2.4 kHz = 300–2700, 2.7 kHz = 150–2850,
  3.0 kHz = 80–3000. The upper cutoff slider is capped at 3000 Hz.
- Preset highlighting matches both cutoffs, not only the width. Switching to
  digital highlights the matching digital preset; auto-tune now refreshes the
  highlight after moving the band.
- The digital **80–1.2k** preset is gone. Digital 3 kHz is 80–3000 Hz;
  narrower digital presets are clamped below 3 kHz.
- Switching the audio waterfall between Input and Filtered keeps the existing
  canvas history. Verified with 3000 ms of playback: 21,297 painted pixels
  before, after Input and after Filtered; the title changes, the history does
  not clear.

## S-meter and S/N cadence (same version)

- The IC-7300 CI-V `15 02` reply is two BCD bytes; the app was reading only
  the first byte, so a real `01 20` (120 counts, S9) displayed as raw 1. It now
  decodes the pair (`bcd_byte(f[4])*100 + bcd_byte(f[5])`), shows S9 as `S9.0`
  and uses `+dB` over S9. Verified with synthetic frames: `01 20` -> 120
  counts/S9, `02 55` -> 255 counts/S9+67.5.
- The in-band S/N estimate now uses a **2 s** history (20 scans at 100 ms)
  instead of 10 s, with faster smoothing and a 0.5 dB display threshold. Label
  reads `In-band S/N (est., 2 s, 0 dB centre)`; verified `live.snrHist`
  stays at 20 samples while playing.

## Scope tuning arrows (same version)

- Left/right arrows sit either side of the frequency readout. Each click
  requests a 100 Hz (0.1 kHz) change through `/api/rig/set`, without the 1 kHz
  drag quantizer; the readout updates immediately and polling confirms the
  radio. Arrows are disabled while no radio frequency is available.
- Verified with a mocked rig: 7.1000 MHz -> left arrow 7.0999 MHz -> two right
  arrows 7.1001 MHz; both arrows enabled only when `live.rigHz` is finite.

## S-units readout and suppression pumping (same version)

- The scope's right-hand width/`CI-V` remark is gone. The S meter now reads
  `S-units: 9.0`, `S-units: 9.0 +20`, or `S-units: —` when no radio is
  present. The leading `S` is gone and the value is rounded to the nearest
  0.5. Verified with mocked meter replies and a scope paint with no remaining
  `#scope-span` element.
- Pumping at high suppression had two sources:
  - the output pause gate gated on `suppression_db > 12` even while speech was
    active, closing and reopening between syllables;
  - the AGC/level restoration raised gain by whatever a strong suppressor
    removed, so suppression fluctuations swung the gain by up to 12 dB.
- The gate now requires a real pause (`!active` and 450 ms quiet; −30 dB only
  after 2 s without speech evidence). The output ALC and the external level
  matcher taper restoration out as suppression rises (`1 − suppression/12`)
  instead of switching at a boundary.
- Furnace-only, suppression level 10, 6 s: output gain range fell from
  **6.2…18.6 dB** (12.4 dB swing) to **0.8…3.5 dB** (2.7 dB); no pause-gate
  events below −3 dB. Worklets rebuilt and the output worklet cache version
  bumped to `v=4.5.7-v3`.

## Display layout and signal defaults (same version)

- The graph legend is one line directly under the audio output graph:
  `Receiver AF`, `Sent to speakers`, `Notch`. The `Shared input/output band ·
  drag to shift` label is removed; the canvas keeps its drag hint in the
  accessible name.
- The graph x-axis now ends at **3.5 kHz** (ticks every 0.5 kHz) instead of
  4 kHz. Live, static and packed remote curves are truncated or clipped to
  `SPECTRUM_MAX_HZ = 3500`, and the pointer/edge-drag mapping uses the same
  limit. The audio waterfall still spans 3 kHz.
- Below the legend is the separator line, then the band centre and lower/upper
  cutoff sliders, then the band-preset row. The slider labels use the same
  small muted style as the `Input · AF/IF` and `Speaker output` meter labels
  (10.5 px, 400 weight, `#a4becd`), and the values use the meter value style
  (14 px, 700, tabular). The `.control` bottom separators are removed inside
  this block, so no line appears under the sliders.
- The three slider rows now use the meter row metrics: 1 px vertical padding,
  a 2 px label-to-track gap, 6 px tracks with 9 px radius and the `#293e51`
  track background, and a 16 px cutoff gap. Measured row height is 31 px
  against 30.8 px for the `Input · AF/IF` row.
- The visible "Bandpass filters" heading and its On/Off switch are gone; the
  bandpass remains always applied and `enable_bandpass` stays hidden in the
  DOM for persisted settings.
- The impulse/interference switches remain in the left control column under
  their "Interference suppression" heading. The **General** sub-switch is now
  a button and toggles general interference suppression; it follows
  `enable_notch` like the main switch.
- Solar comb now defaults **off** for new sessions and after Reset; the quick
  Solar switch and status line follow it. A saved preset can still enable it.
- The conventional chain starts at **4 / 10** whenever the app opens the live
  input. Session restoration no longer leaves the readout at `Custom`; a saved
  ladder level is shown as `N / 10`, and custom strengths still show `Custom`
  when restored from the explicit button.
- Verified: graph → one-line legend → separator → small labels/sliders →
  presets → band scope, with `#bandpass-panel h2` and `.stage-toggle` absent,
  all three slider `border-bottom-width` values 0, the switch panel back in
  `#core-controls`, General toggling `enable_notch` true → false → true, and
  `4 / 10` after a simulated live-input startup.

### Three display boxes

- The display desk is divided into three bordered inner boxes with a 12 px gap:
  upper = audio graph + legend + bandpass; middle = band scope + band buttons;
  lower = S/N, Input AF and Speaker output indicators plus the activity line.
- The spectrum canvas is queried inside the detached wrap during construction,
  so it is moved into the upper box before the panel is attached; it is not
  left as a sibling above the boxes.
- All three boxes are 602.4 px wide. The band slider, spectrum canvas and S/N
  track are each 576.4 px, so the band and indicator rows share the same
  insets; the Input/Speaker tracks are 280.2 px each.

### Band scope margins

- The band-scope plot now uses **15 px** insets on both sides (was 58 px left,
  15 px right of the 760 px canvas), so the black margins match. The frequency
  slider uses matching 1.974 % margins and therefore spans the same plot area.
- The frequency axis under the slider is shown again with **7 labels**: both
  span edges plus five intermediate values, at **1 kHz resolution** (three
  decimals, no 100 Hz digit). The first and last labels are edge-aligned so
  they stay inside the box; the band buttons stay below.
- Verified: canvas 576.4 px wide, plot area and slider both 662.0–1215.6 px,
  `#scope-axis` height 14 px with labels `14.000, 14.058, 14.117, 14.175,
  14.233, 14.292, 14.350`.

### Band-edge mouse dragging

- The spectrum passband can still be dragged as a whole to shift the band.
  Dragging within 10 canvas px of either drawn edge now changes that cutoff
  directly (`ew-resize` cursor); the dedicated lower/upper sliders remain.
- Edge drags clamp to the 80/3800 Hz limits and to the existing minimum width
  (400 Hz SSB, 50 Hz digital), without pushing the opposite edge.
- Verified with mouse drags: lower 80 → 425 Hz, upper 3000 → 2655 Hz; direct
  clamp checks gave lower 2600 Hz against a 3000 Hz upper and upper 480 Hz
  against an 80 Hz lower.

### S/N with no signal

- The estimator gates on absolute in-band level before computing the
  peak-to-floor difference. Digital silence or only the analyser floor shows
  `— dB`, the label `In-band S/N (no signal)` and an empty idle bar instead of
  a false `0.0 dB`.
- It also requires a **0.3 dB** peak-to-floor spread over the 2 s window.
  Stationary noise measured 0.01–0.11 dB on the furnace, solar, live-solar and
  radio-static recordings and now shows no signal. Speech measured 0.44–1.69 dB
  and still displays, including a weak `+0.5 dB` segment.
- It waits for four 100 ms scans before displaying an estimate.
- The displayed value uses a time-based exponential smoother with a **2.5 s**
  time constant (`alpha = 1 - exp(-dt/2.5)`), replacing the old fixed 0.6
  step. A short flat window keeps smoothing the prior reading for up to 2.5 s
  before the no-signal gate clears the meter; with no prior reading
  (noise-only) it stays at `—` instead of showing the low spread.
- A 6 s sample at 100 ms on `HAm_German_80m.wav` measured a maximum step of
  **0.48 dB** and a mean step of 0.22 dB.
- Verified during playback: 10 s silent WAV and `radio_static.wav` both showed
  `— dB` / no-signal / 0 % bar; `HAm_German_80m.wav` showed `+0.5` to `+1.3 dB`
  with the normal 2 s label. A 5 s sample at 100 ms showed a maximum smoothed
  step of about 0.5 dB while the value moved, apart from the deliberate
  no-signal reset.

### Distortion message lifetime

- The red output-boost reduction message under the input/speaker meters now
  clears **5 s after the last automatic reduction**; the normal RMS/boost line
  returns. Each new reduction restarts the 5 s timer, and an engine change or
  output-graph rebuild clears it immediately.
- Verified by forcing a notice: before shows the message with the
  `distortion-warning` class; after 5.5 s the activity line reads
  `RMS: … · output boost 1.5×` with the warning class removed.

## Weak-signal neural output level

- On `HAm_German_80m.wav` with DPDFNet-8 at 95 % wet, a weak 0 dB-class signal
  measured **−21.9 dBFS input** but **−48.5 dBFS speaker output**; the ALC
  reported `suppression_db` 26 dB and left gain at unity because the 12 dB
  restoration taper had reached zero.
- The output ALC and the external level matcher now use an engine-aware
  restoration knee: 12 dB for conventional, 24 dB plus a **0.6 floor** for
  neural. The floor restores part of the model's level loss on confirmed
  speech; the final limiter absorbs the peaks.
- The fixed boost is **1.5× conventional / 2.0× neural**, reset when the engine
  changes. The distortion guard accepts more limiting on the neural path
  (peak 0.999, compressor reduction −4 dB, three consecutive scans) than on
  conventional (0.99, −2 dB, two scans).
- Re-measured on the same file: **−25.2 dBFS output**, ALC gain **+19.9 dB**,
  boost held at 2.0×, no automatic reduction. The output is within about 3 dB
  of the input while the model still supplies its relative noise reduction.
- Worklets rebuilt (`python3 build_worklets.py --check`) and the output worklet
  cache version bumped to `v=4.5.7-v5`.

## 80 m tuning step

- SSB band-tick drags now quantize to 1 kHz instead of 500 Hz. The IC-7300's
  active tuning step is 1 kHz, so the old half-kHz request left the tick between
  real radio steps. Verified `quantizeRigFrequency(3_600_500)` -> 3,601,000.
- Digital mode keeps its 200 Hz step.

## DPDF model correction (same version)

The pretrained 16 kHz DPDFNet-8 checkpoint mutes real SSB. The model must be
evaluated through the live stream (48 kHz, 20 ms packets, stateful FIR and the
shared 80–3000 Hz receiver front end), not whole-clip forwards.

Streamed on `HAm_German_80m.wav`, 63–73 s:

| Model | Output | Correlation with dry |
|---|---:|---:|
| 8 kHz `dpdfnet8_8khz` | −22.5 dBFS | 0.985 |
| 16 kHz pretrained `dpdfnet8` | **−97.9 dBFS** | 0.197 |
| 16 kHz SSB fine-tune (step 1000) | **−19.5 dBFS** | **0.994** |

Over the whole 4:46 QSO in 5 s blocks, the pretrained 16 kHz model was below
−30 dB in **55 of 57 blocks**; the 8 kHz model was below −30 dB in **0 of 57**.
The same pretrained-16 kHz mute reproduced on the French 40 m, UK 40 m and
VA2AM recordings (−95…−101 dBFS). The step-1000 fine-tune preserved all four
(−19.4…−30.6 dBFS, correlation 0.99…1.00).

Why not return to 8 kHz: it preserves SSB but adds broadband energy above
2.7 kHz, the band the operator objected to. A 2.7 kHz post-filter and the
`mild`/`strong` softening modes reduce that error but also remove speech in
the same band; they do not remove the 8 kHz model's band-edge artefacts. The
16 kHz fine-tune keeps the 16 kHz Nyquist and was trained on 300–3100 Hz
band-limited speech, so it preserves SSB without the 8 kHz high-band penalty.
Its streaming weighted WRR is 58.5 versus 58.2 for the 8 kHz model (see
`experiments/dpdfnet-ssb-finetune-20261109/README.md`).

Implementation:

- `StatefulDpdfStream` accepts an optional `onnx_path`.
- `StreamBackend` selects `dpdfnet8_ssb_step1000.onnx` from
  `ssb/suppression/neural/models/` by default. Missing weights fall back to
  `dpdfnet8_8khz`, never to the pretrained 16 kHz model.
- `SSB_LAB_DPDF_MODEL` selects `auto` (default), `16k-ssb`, `8k`, `16k`, or an
  explicit `.onnx` path.
- No worklet rebuild is required; `python3 build_worklets.py --check` remains
  clean. A server restart is required to load the new backend.
