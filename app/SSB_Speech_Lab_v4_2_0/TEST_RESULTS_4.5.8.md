# SSB Speech Lab 4.5.8 — DeepCW CW engine (2026-11-17)

The two old CW entries (`CW (built-in)` and `CW (multi, cw-dit)`) are gone.
The digital dropdown now lists:

- `CW (DeepCW single - built in)`
- `CW (DeepCW multi - built in)`

`CW (fldigi)` remains for operators who want fldigi's own CW decoder.

## Engine

- Vendored `e04/deepcw-engine` models (MIT): `model.onnx` (wide, 65 bins over
  400-1200 Hz) and `model_narrow.onnx` (3 bins around a carrier). The streaming
  posterior stitcher and pileup tracker are ported from
  `e04/web-deep-cw-decoder` (MIT). Models and licence live in
  `ssb/digital/models/deepcw/`.
- The model's training front end is 3200 Hz, 256-point FFT, 48-sample hop:
  12.5 Hz bins and 15 ms frames. The port computes the same time-frequency
  tiling directly at 48 kHz (3840-point FFT, 720-sample hop), so no resampler
  discards carriers above 1.5 kHz. Single-channel uses the wide model for
  400-1200 Hz and the narrow model for other tones; multi-channel detects
  carriers anywhere in the 100-3000 Hz band and runs one narrow decoder per
  channel.
- Removed `ssb/digital/cwdit.py`, the bundled `cwdit` binary and its notice.
  The old in-process `CWDecoder` class and the unused multi-note scan helper
  are removed; the dropdown no longer renders `label — decoder` twice.

## Verification

- Synthetic 48 kHz CW, 20 WPM, `CQ CQ DE N0CALL`, single-channel at 150, 300,
  700, 1100, 1200, 1500, 1860, 2064, 2500 and 3000 Hz: every tone decoded
  `CQ CQ DE N0CALL`.
- Two-channel mix at 600/900 Hz and at 1860/2064 Hz: both carriers opened and
  decoded `CQ CQ CQ` / `DE DE DE`.
- Live HTTP path on the running server: `POST /api/digital/start` with
  `{stream:true, mode:'cw_deepcw'}` + `POST /api/digital/feed` returned
  `CQ CQ DE N0CALL`; `cw_deepcw_multi` returned a `[703 Hz]` channel line.
- File path: the same synthetic WAV decoded through `start_file` for both
  modes; the multi output carries one `[frequency Hz]` header per channel.
- Multi-channel text is served as structured `channels` entries in
  `/api/digital/status`; the UI renders one stable line per carrier instead of
  interleaving chunks from different channels. Real-time two-carrier run:
  `[1863 Hz] CQ CQ CQ CQ CQ CQ` and `[2062 Hz] DE DE DE DE DE DE DE DE DE DE`.
- `GET /api/digital/status` returns the two new labels and decoder names;
  the served `digital_ui.js` builds exactly those option strings.

## Digital panel cleanup

- The heading is now `Digital modes`; the `D` section marker is gone.
- Mode, CW speed and `Reset decode` sit on one row.
- The CW-speed `Auto` button is gone. DeepCW's CTC decoder does not estimate
  WPM, so the button could only misreport a stale value. The speed field still
  sets the transmit speed.
- `CW tone` and `Auto-tune` are gone. Multi-channel decoding detects and
  follows carriers itself; the single-channel path now detects the strongest
  keyed carrier from the first two seconds of audio and uses the narrow model
  when it is outside the wide model's 400-1200 Hz band.

## In-band S/N estimator

- The meter no longer uses the signal itself as its noise floor. Noise density
  is taken from guard bands adjacent to the selected passband (200 Hz minimum,
  half the passband width), then scaled by the passband bin count. Narrowing a
  CW filter therefore lowers the noise power and raises the displayed S/N.
- Pure noise produces no signal estimate: a floor needs at least 1 dB over the
  guard-band noise, and a stale sub-1 dB reading is cleared immediately. The
  no-signal label returns after about 2 s. Changing band edges resets the 2 s
  history and the 2.5 s exponential smoother so old wide-band values cannot
  linger.
- The 2.5 s time-based exponential smoothing (`1 - exp(-dt/2.5)`) is unchanged.
- Runtime check with a synthetic analyser spectrum: noise-only at 600-800 Hz
  and at 80-3000 Hz both settle to `— dB`; a +25 dB keyed carrier at 700 Hz
  settles to +13.5 dB.

## Limits

- DeepCW multi-channel is capped at five simultaneous carriers, matching the
  reference tracker.
- The multi tracker needs about 2 s of audio before the first channel opens.
