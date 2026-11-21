# Corrected RTTY decoder (experimental branch, 2026-11-20)

**Source and scope.** This decoder is a GPLv3-or-later adaptation of
[ckoval7/pydigi](https://github.com/ckoval7/pydigi),
upstream commit `99646af82ab2ddb7b274bc731ace64ec792bc883`.
The unmodified upstream `pydigi/modems/rtty_decoder.py` fails exact clean
round-trip decoding at 45.45 baud / 170 Hz shift for 26, 86 and 560-character
messages. It also instantiates but does not use symbol-timing recovery,
quantizes each Goertzel window to `int(fs/baud)` samples, and checks stop bits
in fixed windows without compensating for 1.5-stop-bit framing.

**Corrections implemented.**

- Continuous quadrature mark/space energy discrimination with persistent
  low-pass filters and oscillator phase; no nonoverlapping, whole-symbol
  Goertzel timing windows.
- Detect each valid 1→0 start transition after sustained mark.
- Sample start, 5 LSB-first data bits, and stop at fractional-sample bit centres,
  referenced to each new start transition (re-lock every character).
- Accept the full 1.5 stop-bit interval by waiting for the next start edge.
- Preserve ITA-2 and US-TTY letters/figures shift states, and preserve DSP state
  across packets and 48kHz→8kHz decimation.
- Keep AFC disabled/unimplemented; frequency-offset tolerance does not equal
  AFC. Detector contrast is **not** a calibrated character-confidence score.
- Retain existing Digital modes mode ID, decode-window text and HTTP API for
  live/audio-file/browser streams. RTTY defaults to 1000 Hz centre, with mark
  at 915 Hz and space at 1085 Hz. A manually selected tuning centre is retained.

**Validation.** The new `tests/test_rtty_fixed.py` executes independent
continuous-phase FSK synthesis (not pydigi's transmitter), with an ITA-2 table
reference check, 26/86/560-character exact decode checks, synthetic white
Gaussian noise at 5 and 0 dB, ±15 Hz tuning offsets, ±1000 ppm nominal baud
rate deviation, silence and 48kHz chunk-state equivalence. The separate
`tests/test_rtty_integration.py` checks the real `DigitalSession` file and
browser-feed paths, including text-window entries. The old actual-upstream
class runs separately in `tests/rtty_pydigi_candidate_audit.py` and is
expected to fail: retain it as a negative regression baseline.

**Release limitations.** Clean synthetic and AWGN tests do not establish
performance on real amateur-radio interference, adjacent signals, QSB,
selective fading or distorted audio. No qualified 5 dB SNR on-air claim;
no formal timing-jitter margin measurement; no calibrated DCD/AFC. Compare
with an independently recorded fldigi reference signal and on-air clips
before promoting this draft branch into a tagged production release.

**Licensing.** The corrected code and copied Baudot tables retain
GPL-3.0-or-later attribution and license obligations, the same obligations
that arise from fldigi-derived code elsewhere in the project. The full
license is at `pydigi_vendor/LICENSE`; the overall redistributable bundle
needs its corresponding licensing review.
