# SSB Speech Lab 4.5.3 — CW and data-mode fixes (2026-11-15)

## Voice-input overflow

- The full-duplex microphone stream is separate from the receiver path; it
  only feeds the radio output while PTT/VOX is keyed.
- It now closes 0.6 s after PTT or VOX becomes idle, releasing the microphone
  and stopping PortAudio input-overflow warnings.
- PortAudio `input overflow` is recorded as a warning count, not displayed as
  `TX: input overflow`.
- The stream uses a 2048-sample block and high latency to reduce callback
  overruns.

## Built-in CW decoder

- `cw-dit` is optional and is not installed in this environment.
- The stream worker previously required `cw-dit` to find a note, so
  `CW (built-in)` never created a decoder. It now falls back to the built-in
  `_scan_cw_note()` scan when `cw-dit` is absent or returns no streams.
- Generated-CW test: a 20 wpm 700 Hz `CQ CQ DE VA3MQS` stream produced
  decoded text and a measured 20.0 wpm.
- The `CW (multi, cw-dit)` mode remains in the selector for installations that
  have `cw-dit`.

## Data-mode controls

- Entering Digital mode hides the Voice transmit box.
- A Data transmit box replaces it with a TX toggle (flrig/CI-V PTT) and an
  output-volume slider tied to the final output gain.
- TX auto-releases after 120 s and is released when leaving Digital mode.
