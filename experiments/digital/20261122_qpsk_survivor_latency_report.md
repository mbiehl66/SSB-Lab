# Real-time QPSK31/63 with irreversible Viterbi survivor convergence

**Status:** draft experiment, not merged to app production. Date 2026-11-22 UTC. This is a follow-on to the [828-trial transmitter-preamble / fixed-traceback study](20261122_qpsk_startup_latency_report.md), not a replacement for its results.

## Algorithm

Existing QPSK uses a rate-1/2, K=5 convolutional code, 16-state Viterbi decoding with **32-symbol fixed traceback**. This delays bit commitment by approximately **1.024 seconds at QPSK31** and **0.512 seconds at QPSK63**, in addition to any transmitted preamble. Shortening traceback uniformly to 16 symbols halves this contribution but can increase character errors under fading.

Experimental mode \`qpsk_early_survivor_release=True\` instead tests the **oldest undecided bit** of the 16 finite current survivor paths, once at least 12 or 16 symbols have accumulated. If all survivor paths share that bit, the decoder commits it immediately. Otherwise it waits, up to the original fixed 32-symbol traceback. Future Viterbi survivor paths must extend one of the current survivors, so a bit unanimously shared by *all* current survivors cannot change in later Viterbi best paths. No ground-truth text, injected SNR, external frequency label or training data enters this decision. All normal carrier tracking, FEC metric, FIR, symbol timing, varicode and DCD state remains continuous. **No audio buffer is added.**

The decoder retains at most 32+1 symbol survivor decisions and only the most recent 256 release-depth samples for diagnostics; there is no unbounded memory growth. The original noisy pydigi PhaseAFC remains disabled. The feature is explicitly **off by default** in \`digital._psk_receiver\` and available via \`qpsk_early_survivor_release=True\`, independently of the optional real-time frequency tracker.

## Exact decisions/streaming safety tests

[Final passing unit/regression run](https://github.com/mbiehl66/SSB-Lab/actions/runs/44975672098) compared the emitted Viterbi bitstream prefix against the original fixed-32 decoder for both QPSK31/63, clean ±5Hz, Gaussian noise, synthetic 12dB QSB and noise-only cases. **The recovered bits matched exactly**, with only their release timing changed. Clean character results were identical, output was chunk-invariant, and app factory defaults remained unchanged.

Note: an earlier Viterbi bit may be passed through the existing **DCD/squelch at a different time**, so mathematical bitstream identity does not guarantee identical output text in all noisy/fading conditions. CER must be measured separately.

## Measured performance: 34 known-text scenarios per mode

Two new project-generated PSK messages/seeds, paired real on-air W6IWI RTTY interference (370–405s; contains transmissions and is **not noise-only**), audio-band AWGN, ±5/±8Hz carrier offsets, 12dB sinusoidal QSB and a +30Hz/+6dB adjacent QPSK station. One standard TX **64-symbol preamble** was retained. Every variant received identical incoming audio in 1024-sample streaming blocks; first nonempty text output timestamp and full-string Levenshtein CER were recorded. These are **unweighted means across a deliberately difficult set of conditions**, not on-air mean CER predictions. No third-party transmitter was used.

| Mode/receiver | Mean CER | Median first character, *clean project TX* | Median processing real-time factor |
|---|---:|---:|---:|
| QPSK31 fixed32 | **16.47%** | 3.435 s | 0.1040 |
| QPSK31 fixed24 | 16.62% | 3.179 s | 0.1038 |
| QPSK31 fixed16 | 16.98% | 2.923 s | 0.1038 |
| QPSK31 **survivor-convergence**, min16/full32 | **16.62%** | **2.891 s** | 0.1066 |
| QPSK63 fixed32 | **25.69%** | 1.717 s | 0.0953 |
| QPSK63 fixed24 | 26.34% | 1.589 s | 0.0948 |
| QPSK63 fixed16 | 26.55% | 1.461 s | 0.0948 |
| QPSK63 **survivor-convergence**, min16/full32 | **25.76%** | **1.451 s** | 0.0990 |

The min12 and min16 survivor algorithms produced **the same aggregate CER and first-character times** in this two-seed matrix. A **minimum 16-symbol convergence depth** is a more conservative research option for further testing. Both had **zero emitted false characters** on four six-second noise-only or non-QPSK HF-interference controls per mode.

At QPSK31, a clean exactly tuned transmission showed **544ms shorter time to first character** with nearly unchanged aggregate CER; QPSK63 was **267ms shorter**. In 0dB AWGN + 12dB QSB +5Hz offset on QPSK31, the 32-symbol full-depth and survivor-agreement variants decoded both messages at **0% CER**, while fixed16 introduced an error in each (2.33% / 2.63% CER). The dynamic mode held the longer traceback under that ambiguity.

For some other conditions (including clean +5Hz QPSK31 carrier offset), survivor paths did not converge early and first-character time **did not improve**; this is intentional. Do not claim guaranteed or constant output delay.

## Real-time interpretation

The new decoder uses no audio lookahead or multi-second buffering. Its additional Viterbi path-consensus checks raised Linux GitHub runner median processing RTF slightly: QPSK31 **0.1040 → 0.1066** and QPSK63 **0.0953 → 0.0990**, all much less than 1 on those runner CPUs. This is *not* a latency/CPU proof on the user's Mac audio pipeline; actual callback headroom and scheduling jitter must be tested there.

**The first-character measurements still include the legacy transmitted 64-symbol phase-reversal preamble:** 2.048s QPSK31 and 1.024s QPSK63. A receiver can shorten its traceback but cannot display text that the transmitter has not sent. The separate preamble-length experiment shows shorter SSB Lab TX preambles reduce total startup time, but very short TX preambles lost characters, and **external fldigi/MultiPSK interoperability has not been established**. Preserve the 64-symbol TX default.

## Deployment decision

- Keep BPSK31/63 fixed stateful Kaiser FIR from draft PR20, no SNR classification or multi-second buffer.
- For QPSK31/63, prefer **survivor-convergence with min16 / full32 fallback** as the candidate receiver-side latency reduction rather than always fixed16. Keep it **explicit opt-in** pending independent on-air testing.
- Maintain the tested 24-symbol, no-buffer frequency tracker with confidence-gated NCO retuning (draft PR21); do not reintroduce the pydigi always-on phase-AFC integrator.
- Perform independent known-text fldigi/MultiPSK interoperability tests, longer multi-seed stochastic fading and drift, independent real-radio noise and adjacent QRM; verify actual Mac audio callback throughput and no long-duration noise-only false characters.
- Do not change production TX preamble, QPSK option defaults or merge into main based on these short self-generated tests.

## Permanent, exact sources

- [PR23: experimental code](https://github.com/mbiehl66/SSB-Lab/pull/23)
- [QPSK31 190 trial rows](20261122_qpsk31_survivor_convergence.json)
- [QPSK63 190 trial rows](20261122_qpsk63_survivor_convergence.json)
- [Benchmark driver](../../app/SSB_Speech_Lab_v4_2_0/tests/benchmark_qpsk_survivor_release.py)
- [Unit tests](../../app/SSB_Speech_Lab_v4_2_0/tests/test_qpsk_survivor_early_release.py)
- [Decoder implementation](../../app/SSB_Speech_Lab_v4_2_0/pydigi_vendor/modems/qpsk_decoder.py)
- [Full benchmark](https://github.com/mbiehl66/SSB-Lab/actions/runs/44975568413)
- [Fixed preamble/traceback study](https://github.com/mbiehl66/SSB-Lab/pull/22)
