# SSB Speech Lab 4.5.4 — real CW clips (2026-11-15)

## What was missing

The package had only the built-in CW decoder, fldigi CW, and the cw-dit
multi-channel option. The cw-dit binary was not installed, so `CW (multi,
cw-dit)` reported unavailable. multimon-ng was detected by the tool scan but
was never wired to a decoder. pjsg/cw was never part of this repository.

## Real clips

`data/radio_real/digital/Morse on HAM radio 170805.mp3` (8 kHz, 404 s):

- built-in decoder: mostly noise/`?` characters.
- bundled cw-dit with `--scan`: channels at 1860 and 2064 Hz, including
  `R HAMBURG`, `YO3BOQ`, `DL2SWK`, `QSL`, `73`, and readable report text.

`websdr_recording_start_2026-11-12T01_33_09Z_7015.8kHz.wav`:

- cw-dit found the 1314 Hz channel and decoded `YT1DB` and associated text;
  the built-in decoder produced mostly `E`/`I` noise.

## Auto-tune

`/api/digital/tune` on the real Morse file returns 1850 Hz (score 32066,
9.78 transitions/s, 42.7 ms median mark). It now uses the already-running
receiver capture instead of opening a second InputStream on the same USB
device; the old stale numeric device id could select the wrong input. With no
live capture it resolves the radio USB input rather than the system default.

## Decoder availability

- cw-dit 0.1.0 binary is bundled at `ssb/digital/bin/cwdit`.
- fldigi CW remains available through fldigi.
- cw-dit multi-channel live/file decode is available.
- multimon-ng and pjsg/cw are not integrated.

## Limits

The real clips are noisy, multi-signal recordings; cw-dit is materially better
than the built-in decoder but still produces errors. No human-verified
transcript exists for these clips.
