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

## Actual on-air audio benchmark (2026-11-20)

The three unmodified mono 8 kHz WAVs came from the operator's
[W6IWI RTTY audio archive](https://w6iwi.org/rtty/audio/).
We ran both the original frame-fix version and the improved candidate
using the same 8 kHz dual-channel filtering and the same 60-second
stream-processing chunks. These are distinct from the synthetic tests.

| WAV / tuning | Earlier decoder | Improved decoder |
| --- | --- | --- |
| 2022-06-14, 20 m, mark 2122 / space 2292 Hz | 3.644% estimated CER; 52 completely correct phrases | **2.616%**; **82** correct phrases |
| 2022-03-15, 40 m, mark 2047 / space 2215 Hz | 48.233% estimated CER; 0 correct phrases | **33.425%**; **24** correct phrases |
| 2024-04-15, 20 m RY test, mark 2118 / space 2288 Hz | 623 Rs, 556 Ys, 5 complete `TEST DE W6IWI` headers | **968 Rs, 950 Ys, 19** complete headers |

For the first two recordings we compared decoded text with a reconstructed
`"\\r\\n\\r\\n{number:02} THE QUICK BROWN FOX JUMPED OVER THE LAZY DOG'S BACK. TEST DE W6IWI"`
reference repeated for 00–99 (7,300 reference characters). The score
includes insertions, substitutions and deletions, including control
characters; NUL was excluded from the decoder's output. The benchmark
is an **estimate against a reconstructed test tape**, not independently
supplied ground-truth transcripts, and it is in-sample tuning on these
same three recordings. The third RY test is documented by
[W6IWI DSP TU Part Two](https://w6iwi.org/rtty/DspTU2/) as 30 lines of
35 RY pairs (1,050 Rs and 1,050 Ys). Counts include any erroneous R/Y
outputs and are not themselves a character error rate.

Key changes selected after the full-audio evaluation: two-pole 60 Hz
tone baseband lowpass, slow 24-second causal energy equalization between
mark and space (bounded gain ratio 0.4–2.5), 7 ms causal discriminator
averaging, and a mark-to-space start edge accepted after a 0.20-bit
stable mark interval (rather than 0.36 bit). Fractional 45.45 baud
sample scheduling, per-character timing recovery, 1.5 stop-bit
handling, and DSP continuity between packets remain unchanged.
W6IWI's punctuation uses **US-TTY** rather than the ITA-2 apostrophe
mapping: the application adapter defaults to US-TTY and can be
constructed with `use_ita2=True` to use the alternative table.

Reproduce the improved decoder score by downloading the WAVs and running:

```sh
cd app/SSB_Speech_Lab_v4_2_0
python -m pip install rapidfuzz
python tests/benchmark_rtty_w6iwi.py \\
  --march /path/to/websdr_recording_2022-03-15T05_45_16Z_7086.0kHz.wav \\
  --june /path/to/websdr_recording_2022-06-14T23_08_37Z_14086.0kHz.wav \\
  --april /path/to/websdr_recording_2024-04-15T23_12_30Z_14089.1kHz.wav
```

**Important remaining limitation:** even after a 14.8-percentage-point
absolute CER reduction, the 40 m recording's 33.4% CER is not adequate
for reliable message copy. These tuning results do not establish
performance on recordings not used for selection. We have neither a
validated AFC nor a head-to-head fldigi benchmark for these same WAVs.
Real-recording testing is not equivalent to proof of noise robustness
or production suitability.
