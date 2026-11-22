# SSB Speech Lab 4.5.5 — microphone and browser-activity release (2026-11-15)

## Microphone lifetime

- Voice PTT/VOX owns a separate full-duplex microphone stream; it is not
  mixed into the receiver path.
- The stream closes 0.6 s after PTT or VOX becomes idle. A real/fake-PTT test
  confirmed key-on, key-off, and stream closure.
- On browser hidden/unfocused, the page sends `/api/voice/stop` immediately and
  the server also stops the voice stream.
- On page unload, `navigator.sendBeacon('/api/voice/stop')` releases it.
- Server shutdown calls `VOICE.stop()`; receiver capture is stopped by the
  existing `AUDIO.stop()` path.

## Browser activity watchdog

- The page sends `/api/app/heartbeat` every 5 s with `active` true only when
  `document.visibilityState === 'visible'` and `document.hasFocus()`.
- After 20 s without an active heartbeat, the server prints a shutdown notice,
  stops voice and receiver capture, and shuts down its listeners.
- A page that starts hidden/unfocused also gets one 20 s grace period after its
  first heartbeat.
- The timeout is configurable with `SSB_LAB_INACTIVE_TIMEOUT` (minimum 5 s).

## Limits

The timeout was not exercised against the live radio in this pass; the
heartbeat and shutdown path were verified from source and syntax checks.
