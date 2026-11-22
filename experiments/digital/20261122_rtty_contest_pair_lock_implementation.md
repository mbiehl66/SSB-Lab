# Contest RTTY feature: CF1 default, fixed mark/space pair and station-switching test

**Date:** 2026-11-22. **Development branch:** `feature/rtty-contest-locked-pair-cf1-20261122`, based on the verified digital-filter experimental branch. **Status: not production ready; do not merge into main.** Main is unchanged.

## Built-in decoder and RTTY defaults

The built-in `rtty` mode now uses `ssb/digital/rtty_contest.py` and the corrected staged GPLv3+ `pydigi_vendor/rtty_streaming.py`. The existing external fldigi integration remains separately available as `rtty_fldigi`.

On entering built-in RTTY in the host browser, `ssb/digital/digital_ui.js` applies:

- **CF level 1:** multi-frame 0.02, mask 0.18, spectral 0.28.
- **DSP stage order:** multi → mask → spectral; this differs from the normal voice UI's ordered ladder and matches the stateful digital test.
- **RTTY bandpass:** 820–1180 Hz around a 1000 Hz centre; the two nominal tones are 915 and 1085 Hz at 45.45 baud, 170 Hz mark/space shift.
- Neural suppression off, time gate off, automatic notch off, output speech loudness matching/normalization off. A previously selected listening configuration is saved and restored when exiting built-in RTTY.
- The selected audio band centre is sent to the Python receiver on start. Moving the band centre debounces a decoder reset so both tones move **together**; the modem's automatic frequency control remains **disabled**.

The decoder never retunes itself toward a stronger station. Its 1-s tone-pair evidence detector measures two spectral peaks and attempts to distinguish the chosen pair from an adjacent pair. Its text gate is an engineering **prototype**: it can intentionally suppress the wanted text during ambiguous interference and can still leak neighboring text. The current implementation must not be described as verified contest-grade signal separation.

## Completed verification

[GitHub Actions pair benchmark run](https://github.com/mbiehl66/SSB-Lab/actions/runs/45038236421) successfully exercised the source code in Node with the **actual generated conventional AudioWorklet**, 128-sample quanta, and continuous Python RTTY decoding in 4096-sample blocks. [Integration/smoke CI](https://github.com/mbiehl66/SSB-Lab/actions/runs/45038365259) additionally passed a DigitalSession start_stream/feed/text/stop test, selected fixed 170-Hz tone-pair assertions, and JS/Python syntax verification. The CI audio simulation is not a real Mac browser or live contest recording.

| Test case | Measured outcome |
|---|---|
| Clean wanted RTTY, no neighbor | 0% character error (30/30 characters) |
| Neighbor only, 5,10,20,30,40,50 Hz offset and +6 dB | No emitted text in the tested realizations |
| Wanted + neighbor simultaneously, offset 5 Hz, neighbor −6 dB | 3.33% wanted CER |
| Wanted + neighbor simultaneously, offset 5 Hz, equal level | 73.33% wanted CER — garbled/mixed text |
| Wanted + neighbor simultaneously, offset 5 Hz, neighbor +6 dB | 100% wanted CER; output muted |
| Wanted + neighbor simultaneously, offset 10 Hz, neighbor −6 dB | 0% wanted CER |
| Wanted + neighbor simultaneously, offset 10 Hz, equal level | 100% wanted CER; output muted |
| Wanted then neighbor alone after a 350-ms gap | **FAILED:** neighboring callsign `W6BBB` appears in displayed output at each tested offset (5 to 50 Hz) |

The failed handoff is a **critical safety/correctness blocker for contest decoding**: staying tuned to a fixed carrier pair is **not** enough to prevent the receiver from decoding a different nearby operator. We now assert this explicitly in the CI handoff test, which must pass before merging.

## Next engineering requirement

Before a production merge, add a faster **mark-preamble frequency discriminator** that identifies a new 300-ms mark preamble after a transmission break at the selected 915 Hz mark frequency, and prevent text release until the new burst is confirmed at the *operator-selected* centre. This must be tested against 5–50 Hz neighbors at −6, 0, and +6 dB, including alternating transmissions; closely spaced equal-power overlapping stations may still be intrinsically ambiguous and should be shown as ambiguous/muted, not falsely attributed.

An independent off-air RTTY source and macOS audio-device test remain necessary after the synthetic benchmark passes. GPLv3+ notices for the staged pydigi-derived modem must be retained.

## Files

- `ssb/digital/rtty_contest.py`: anchored tone-pair guard and CF1 constants
- `ssb/digital/digital.py`: built-in RTTY session/file/stream decoding and fldigi alternate
- `ssb/digital/routes.py`: selected centre and pair diagnostics
- `ssb/digital/digital_ui.js` and `ssb/interface/interface.html`: mode-specific defaults, restoration and centre retuning
- `tests/test_rtty_contest_integration.py`: clean integration smoke
- `tests/benchmark_rtty_contest_pair_lock_20261122.py`: seeded near-station, overlapping and handoff benchmark
- `.github/workflows/rtty-contest-pair-lock-cf1.yml`: CI and retained JSON/log artifacts

**No files on main were changed.**
