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

## Inactivity no longer exits the app (same version)

- The server-side inactivity watchdog from 4.5.5 is removed. An unfocused
  browser still releases the microphone through the heartbeat/voice-stop path,
  but the application keeps serving until Quit, a signal, or process exit.
- Verified: active heartbeat, then `{"active":false}`; after 8 s the listener
  and `/api/version` still answered. `/api/quit` then exited 0.
