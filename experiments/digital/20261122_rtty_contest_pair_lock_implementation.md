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

---

## Superseding implementation: per-burst mark-preamble lock + continuous-noise carrier activity

**Update 2026-11-22:** The earlier spectral pair guard documented above failed after a valid station ceased transmitting. It was **replaced** by the new `MarkPreambleGuard` and `ContestRttyStream` in `ssb/digital/rtty_contest.py`. The older handoff failure is retained above as historical evidence, not the current outcome.

The new design requires a verified **220 ms contiguous MARK preamble at the operator-selected mark frequency** at the start of *each* RTTY burst. The full preamble audio is buffered and replayed on acceptance so leading Baudot characters are not lost. Mark and space remain `centre±85 Hz`, together exactly 170 Hz apart; no AFC or automatic frequency hopping is allowed. A **120 ms interval without a detected RTTY carrier** invalidates the prior acquisition, so a following station has to qualify independently. Carrier activity now uses 40 ms spectral peak prominence against a local noise floor instead of an absolute-RMS-only silence test; that allows the detector to rearm through continuous Gaussian background noise.

### Verified streaming tests

- [Initial full five-job pass, original burst version](https://github.com/mbiehl66/SSB-Lab/actions/runs/45042221155): all five jobs successful using *actual app-generated* conventional CF level 1 at 48 kHz in stateful 128-sample quanta plus sequential RTTY decoding.
- Original handoff case: wanted `CQ CQ DE VA3AAA TEST 599 599 K` followed after 350 ms by a +6 dB stronger neighboring `QRZ QRZ DE W6BBB RYRY 599 73 K` at **+5, +10, +20, +30, +40 and +50 Hz**. The decoder returned *exactly* the 30-character wanted message and **zero characters from the neighbor** in all six cases (0% wanted CER). The unguarded modem returned both conversations.
- Overlapping simultaneous transmissions: at **+20, +30, +40, +50 Hz**, a neighbor 6 dB weaker yielded **0% wanted CER**; equal-power or +6 dB stronger neighbors were **muted**, avoiding incorrect station attribution in these tests. For +5/+10 Hz weak neighbors also yielded 0% CER, while overlapping equal/strong neighbors were muted. These are one synthetic message and waveform realization per condition, not statistical confidence bounds.
- [Continuous-noise burst-detection test run](https://github.com/mbiehl66/SSB-Lab/actions/runs/45042697143), noise job: added **Gaussian background at 12 dB pre-bandpass SNR throughout the signal and 350-ms gap**. At offsets **+20,+30,+40,+50 Hz**, a +6 dB stronger neighboring RTTY transmission after the wanted one produced **exactly the wanted text and nothing else (0% CER)**, and each neighbor-only control produced no text.
- The same continuous-noise revision passed the `DigitalSession` Python and JavaScript build/syntax smoke checks with a clean 30-character message decoded exactly.

### Scope and remaining validation

The [expanded handoff regression](https://github.com/mbiehl66/SSB-Lab/actions/runs/45042499706) **passed 44/44 exact-text checks** on the first (absolute-gap) burst-gating implementation: for 5, 10, 20, 30, 40 and 50 Hz offsets, weaker/equal/stronger independent neighboring transmissions were rejected; eight A→B→A cases at 20/30/40/50 Hz correctly reacquired the desired operator. The noise-aware replacement passed its 8/8 positive/negative continuous-noise cases in [run 45042697143](https://github.com/mbiehl66/SSB-Lab/actions/runs/45042697143). The **final 44-case handoff job for the noise-aware implementation is now complete and successful**: 44/44 strict exact-text tests passed, including 18 neighboring-only cases, 18 wanted→neighbor exchanges, and 8 A→B→A reacquisition cases. All six workflow jobs in [run 45042697143](https://github.com/mbiehl66/SSB-Lab/actions/runs/45042697143) succeeded (smoke, near, middle, far, noise and handoff). No synthetic character leakage was observed in these pre-specified cases. This remains an **experimental receiver**: real contest transmissions may use shorter/no MARK preambles, overlapping carriers can create undecodable mixtures, continuous noise is only one synthetic realization/SNR, and the 40-ms carrier detector's threshold has not been independently calibrated over variable RF/IF/AGC levels. Do not infer production-grade station identification, on-air carrier-detect performance, or Mac audio-device timing from these Node/Python simulations.

The required **CF1 conventional default + 820–1180 Hz bandpass** is preserved on this feature branch. The separate `rtty_fldigi` fallback has also been added to `DIGITAL_MODES` to ensure it appears as a selectable mode rather than merely existing in internal adapter mappings. No main-branch change.

- [Final mode-fallback integration run](https://github.com/mbiehl66/SSB-Lab/actions/runs/45042799490) also completed all six jobs successfully after exposing `rtty_fldigi` in `DIGITAL_MODES`, including DigitalSession smoke, near/middle/far offsets, Gaussian-noise handoff, and the full strict handoff matrix.
