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
