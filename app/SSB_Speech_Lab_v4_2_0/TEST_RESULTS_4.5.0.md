# SSB Speech Lab 4.5.0 — voice PTT/VOX tests (2026-11-15)

Output boost default: 1.5×.

Objective tests only. No RF transmission was keyed and no listening test was
performed.

## Devices and stream

- `/api/voice/devices` enumerated the Yeti microphone as the default input
  (44100 Hz nominal, 48 kHz accepted) and `USB Audio CODEC` output (id 4) as
  the radio output.
- A real full-duplex `sounddevice.Stream` opened on input 3 → output 4 at
  48 kHz, mono, 1024-sample blocks, and reported microphone level
  (−61.8 dBFS in the quiet room).
- `/api/voice/vox` opened the same stream, reported level (−65.7 dBFS), and
  closed/unkeyed cleanly on `/api/voice/vox` with `on:false` and
  `/api/voice/stop`.
- Device IDs changed across app restarts (USB input 5 became BlackHole 2ch).
  Capture now remembers the device name and resolves it on restart; the page
  auto-started the receiver on `USB Audio CODEC` and kept the voice input on
  the Yeti microphone with the radio USB output.

## PTT and VOX keying

Using a fake PTT client so no radio was keyed:

- Manual PTT: `ptt(True)` keyed once and the audio callback marked the stream
  keyed; `stop()` produced the expected `[True, False]` key sequence.
- VOX: with threshold −70 dBFS, ambient microphone level −68.3 dBFS keyed the
  fake PTT; disabling VOX unkeyed it.

## API and UI

- `/api/voice/status`, `/api/voice/devices`, `/api/voice/config`,
  `/api/voice/vox` and `/api/voice/stop` returned HTTP 200.
- A headless Chromium load of the page contained `#voice-panel`,
  `Voice transmit`, `#voice-ptt` and `#voice-vox`.
- The panel is placed immediately after the Inputs box and uses two compact
  control rows: PTT + microphone select, and VOX + sensitivity + dBFS readout.
- Inline UI JavaScript passes `node --check`; the Python backend compiles.

## Limits

The real CI-V/flrig PTT path was not keyed during automated tests. The
microphone-to-radio output stream was opened, but actual on-air audio quality
and PTT timing still require an operator test.
