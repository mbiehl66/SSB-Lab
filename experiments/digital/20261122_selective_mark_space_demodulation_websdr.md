# Frequency-selective RTTY mark/space experiment and second WebSDR recording

**2026-11-22; experimental branch only; not production-ready.** All measurements are from attached user audio and local replay. No change to \`main\`.

## Question, inputs and attribution

Goal: recover the manually tuned RTTY operator when a nearby operator's 170-Hz-shift mark/space signals overlap the wanted 170-Hz-shift pair, without misattributing the strong neighbor's decoded text.

1. Bryce835 uploaded recording \`RTTY on 3587.0kHz.wav by Bryce835(1).mp3\`. The earlier five 7-second, 48-kHz test samples derived from it contain an isolated wanted transmission centred about 1854.98 Hz, another real off-air station from a **different time interval** centred about 1905.89 Hz, and samplewise mixtures of their off-air audio at competitor -6, 0 and +6 dB RMS. Their **50.91-Hz separation is derived from isolated segments; they were NOT an originally overlapping QSO**. Preprocessor used the same local v4.2-bundled CF1 AudioWorklet (0.02 multi, 0.18 mask, 0.28 spectral, order multi→mask→spectral), plus selected-centred 1674.98-2034.98-Hz bandpass, for both receiver variants. The exact feature-branch worklet may differ from the bundled worklet.
2. New upload \`websdr_recording_start_2026-11-22T17_08_24Z_10101.7kHz.wav\`: **233.219 s, 7,119 Hz, mono 16-bit WAV**, with major persistent spectral components near **698.69 Hz and 1145.37 Hz** (~446.68 Hz apart). Inspected 0-8 s, 60-68 s and 160-168 s spectrograms plus peak spectra across the file. Manual 45.45-baud Baudot probes at audio centres about 783.7, 1060.4 and 1230.4 Hz did not yield coherent messages. Running the new selective receiver on six 12-s snippets gave four empty outputs and two small fragments \`KFF!\` and \`QU-\`; these are not valid proof of RTTY traffic. **We cannot verify that this new recording contains standard 170-Hz-shift RTTY. Do not treat it as positive ground truth or as confirmed noise-only data.** It is an unresolved signal-identification sample.

## New staged receiver implementation

\`ssb/digital/rtty_selective.py\` implements \`SelectiveRttyStream\`, exposed in \`DIGITAL_MODES\` as **\`rtty_selective\`** without replacing \`rtty_pair\`, the earlier \`rtty\` preamble receiver, or \`rtty_fldigi\`. It shares CF1 plus selected-centred ±180-Hz bandpass defaults.

- **Immutable manual carrier pair:** MARK centre−85 Hz, SPACE centre+85 Hz, no AFC.
- **Initial competing-pair estimate:** buffer first 2 seconds at 48 kHz and calculate 2-second Hann spectrum; compare joint min(MARK power, SPACE power) at 0.5-Hz steps of centre offsets ±35–70 Hz. Require observed competitor-pair / selected-pair ≥−12 dB **and competitor-pair / median local spectral floor ≥16.5 dB**. These ratios are spectral heuristics, not calibrated RF SNR.
- **Tone-selective interference rejection:** if threshold passes, create two **28-Hz-wide IIR notches**, one at each competitor's estimated MARK and SPACE. Apply them **before** the narrow-band receiver demodulates the two desired carriers. Interferer notch frequencies are held fixed for this pilot (no dynamic tracking yet). Narrow the selected two-pole complex-baseband mark/space lowpass from 30 Hz to **22 Hz**.
- **Framing and text validation:** pass filtered waveform through existing preamble-free \`PairFrameRTTY\`: ≥3 valid framed Baudot characters, 1-s pair evidence refreshed at 0.25-s, and the previous 0.5-s character release delay. The buffered 2-second input is replayed through exactly the same modem in 4096-sample chunks after frequency selection, rather than discarded.
- **Diagnostics:** show selected, estimated competitor, whether notches were enabled, fixed 170-Hz tones, and the initial 2-s buffering state. The operator never auto-retunes to the stronger station.

## Measured output from identical CF1-processed off-air waveforms

The target surrogate reference is \` CQ WAE DE NA2NY NA2NY CQ\` (25 characters), obtained from the **isolated wanted waveform's own decoder output**, not a human-verified transcript. The following are **Levenshtein distances to that surrogate**, not true CER or WER. Scores can be inflated by purposeful muting and are one realization per condition.

| Signal condition | Previous preamble-free 30-Hz pair/frame detector | New 22-Hz detector + automatically selected notches | Change |
|---|---:|---:|---:|
| Wanted alone | 0 | 0 | no degradation |
| Neighbor alone, receiver still tuned to wanted | 25 (empty output, by design) | 25 (empty) | preserved rejection |
| Two simultaneously, neighbor −6 dB | 6 | **3** | −3 |
| Two simultaneously, equal RMS | 19 | **6** | −13 |
| Two simultaneously, neighbor +6 dB | 23 | **19** | −4 (still poor) |

Exact selective outputs: −6 dB \` CQ WAE DE NA2NY NA2CQ\`; 0 dB \`QE CQ WAE DE NA2NY NACQ\`; +6 dB \`  NANN:1\`. The isolated wanted output is exactly \` CQ WAE DE NA2NY NA2NY CQ\`; isolated neighbor at the wrong tuning yields no text.

The detector's strongest competitor spectral offset for these mixed clips is **61 Hz**, although the original independent audio carrier-centre estimate was **50.91 Hz**. This is a measurable spectral bias from the modulation sidebands, which underscores why the estimated competitor frequency should not be treated as accurate radio carrier identification.

## Separate synthetic-stream controls

The actual \`DigitalSession\` path and new class were validated in GitHub Actions. A 30-character known-text synthetic RTTY message was decoded exactly with no neighbor, and with a separately generated adjacent station **50 Hz higher at half the wanted amplitude** (previous pair/frame mode lost one character in the local smoke test). A wrong-station-only signal was suppressed at the selected centre. Additional tests check two-second delayed acquisition and absence of false notches/text on pure Gaussian noise. Seven \`test_rtty_selective.py\` tests were successful in the [smoke CI job](https://github.com/mbiehl66/SSB-Lab/actions/runs/45049200342). The original CI matrix also independently runs the older preamble lock and has no mechanism to certify all real-world selective-Rtty outcomes.

## Limitations and next empirical work

1. **Training/test overlap:** notch width (28 Hz), tone detector cutoff (22 Hz), candidate search (35–70 Hz), and confidence gates were tuned on the same five off-air-derived clips. The table is an optimization/pilot outcome, **not external holdout performance or a generalizable effect estimate**.
2. **Not full multiuser signal separation:** the +6 dB neighbor still dominates; shorter separations 5–30 Hz, two pairs changing during a session, imperfectly estimated offsets, fading and audio-rate drift are not handled.
3. **Two seconds of initial buffering** is a potentially material operational cost for live contest decoding; the notches do not update when nearby stations enter after the observation window. The existing frame guard uses a lifetime frame count instead of a rolling framing-rate DCD.
4. **New WebSDR upload is unclassified**, not evidence of a successful RTTY benchmark.
5. No manually verified RTTY transcripts, source-normalized CER confidence intervals, listening results, or fldigi/GRITTY paired comparison. The current tests use the local bundled v4.2 worklet rather than an exact checkout of the current app worklet.

**Decision:** Retain \`rtty_selective\` only as a separately selectable experimental option; do not merge into \`main\` as the production RTTY default. Next improvements should use annotated independently collected contest I/Q or audio and add competitor offset tracking per burst, robust per-symbol likelihood metrics, and independent 20–50-Hz spacing holdouts.

The conversation supplied \`rtty_selective_markspace_results.zip\` with CSV, JSON, replay script, synthetic pilot and spectrograms. Audio WAVs are available in the earlier \`rtty_cf1_offair_processed_results.zip\` to avoid duplication.
