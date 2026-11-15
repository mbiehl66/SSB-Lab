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
