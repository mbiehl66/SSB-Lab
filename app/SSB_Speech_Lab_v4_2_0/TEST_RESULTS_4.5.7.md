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

## Inactivity lease is five minutes (same version)

- The browser-activity watchdog is back with a 300 s default instead of 20 s.
  `SSB_LAB_INACTIVE_TIMEOUT` overrides it (minimum 5 s).
- An unfocused browser still releases the microphone immediately, but the app
  keeps serving for five minutes before releasing devices and exiting 0.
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

## 80 m tuning step

- SSB band-tick drags now quantize to 1 kHz instead of 500 Hz. The IC-7300's
  active tuning step is 1 kHz, so the old half-kHz request left the tick between
  real radio steps. Verified `quantizeRigFrequency(3_600_500)` -> 3,601,000.
- Digital mode keeps its 200 Hz step.
