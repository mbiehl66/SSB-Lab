# Matched real fldigi–SSB Lab QPSK reception benchmark (21 November 2026)

**Experimental benchmark only; no changes to production or staged SSB Lab's default receiver. Both corrected fldigi jobs completed successfully.**

## Reproducibility and source provenance

- **Source text:** `CQ CQ TEST OF PSK FREQUENCY ACQUISITION DE W1AW 599 73 K`, **56 characters**. The SSB Lab experimental `psk_encode` generated QPSK31 and QPSK63 test audio at 1000−8, −5, 0, +5 and +8 Hz.
- **Same transmission:** Each 48 kHz project-generated waveform was fed in its native format to SSB Lab's baseline `StreamingPSK` and the experimental blind frequency-acquisition wrapper; the same waveform was resampled by a polyphase 6:1 converter, saved as 8 kHz 16-bit mono WAV and fed into **actual compiled fldigi**. The upstream QPSK modes use an 8 kHz sample rate.
- **fldigi source:** [w1hkj/fldigi](https://github.com/w1hkj/fldigi) commit [61b97f4](https://github.com/w1hkj/fldigi/commit/61b97f4133c488063f3de1795c894d22d5032e8a), version 4.1.23 (2022), configured with `--enable-benchmark`. The only upstream source patch was a missing `std::` qualification in the benchmark-only `ofstream` declaration, needed to compile on current GCC. No fldigi receive DSP source was edited. `xvfb-run -a` furnished a virtual X display so the application initialized, but no UI interaction, radio, physical TX or PTT took place.
- **fldigi settings:** QPSK31 numeric modem ID **72**, QPSK63 **73**, nominal received audio frequency 1000 Hz, `--benchmark-afc 0` and `1` independently, `--benchmark-squelch 0`. All 20 fldigi decoding invocations (10 per QPSK mode) exited **0**, and all decoded exactly 56/56 at nominal frequency, confirming the benchmark ran properly.
- **SSB Lab settings:** baseline original phase/Viterbi-based QPSK decoder with DCD on and AFC off; blind candidate obtains frequency from fourth-power symbol phase + Viterbi hypothesis scores without a known preamble, then uses the unchanged staged receiver for text.
- **Primary metric:** complete decoded-stream Levenshtein CER, distance divided by 56. Can exceed 100% if the decoder emits extra characters. Aligned best-window edit distance stored separately as a diagnostic, not substituted in the primary table.

## QPSK31 — observed CER

| Audio carrier offset | Staged SSB Lab original | Experimental blind SSB Lab | fldigi AFC off | fldigi AFC on |
|---:|---:|---:|---:|---:|
| −8 Hz | 100.0% | **0.0%** | 103.57% | 103.57% |
| −5 Hz | 100.0% | **0.0%** | 107.14% | 107.14% |
| 0 Hz | 0.0% | **0.0%** | 0.0% | 0.0% |
| +5 Hz | 100.0% | **0.0%** | 103.57% | 103.57% |
| +8 Hz | 100.0% | **0.0%** | 105.36% | 105.36% |

Baseline SSB Lab returns an empty string at nonzero tested offsets; fldigi returns a largely garbled string. Both are significant decoding failures but not the same user-facing behavior, particularly because fldigi squelch was disabled.

## QPSK63 — observed CER

| Audio carrier offset | Staged SSB Lab original | Experimental blind SSB Lab | fldigi AFC off | fldigi AFC on |
|---:|---:|---:|---:|---:|
| −8 Hz | 100.0% | **0.0%** | 110.71% | 110.71% |
| −5 Hz | 5.36% | **0.0%** | 0.0% | 0.0% |
| 0 Hz | 0.0% | **0.0%** | 0.0% | 0.0% |
| +5 Hz | 5.36% | **0.0%** | 0.0% | 0.0% |
| +8 Hz | 100.0% | **0.0%** | 96.43% | 96.43% |

Note that fldigi **outperforms the current fixed-tune SSB Lab receiver at ±5 Hz in this QPSK63 experiment**, while the blind acquisition matches both at 0% CER. At ±8 Hz, only the experimental blind receiver decoded the full known message.

## What is demonstrated

1. The proposed 112-symbol fourth-power+Viterbi frequency-hypothesis acquisition is **effective at fixed ±5 and ±8Hz QPSK offsets on this 56-character, clean synthetic test**, and its exact-copy results hold for both PSK31 and PSK63 symbols at the same reference text.
2. Compiled native fldigi did run and produce valid raw text (including fully correct clean 0Hz reception in both modes), so the comparison is **real DSP execution**, not a theoretical assertion or imitation decoder.
3. The equality of fldigi outputs with AFC settings 0 and 1 **does not prove** its AFC never helps. Startup/initialization, mode-specific AFC activation and other operating states were not verified here.

## Critical qualifications

- **One deterministic project-generated known-text message** and one TX implementation; no independently verified exact sent-text on-air QPSK message used in this benchmark. External F6CTE MultiPSK samples were separately evaluated for **self-consistency**, not true CER.
- **fldigi `--benchmark-squelch 0` vs SSB Lab phase/Viterbi DCD on**. This is a meaningful structural difference that can affect garbage characters when untuned. Do not interpret the raw CER contrast as an operator-preference survey.
- Only clean audio and fixed carrier offsets; the test **does not cover −10 dB Gaussian noise, fading, close-in co-channel QRM, transient drift, Doppler, arbitrary mid-stream acquisition, memory/CPU load or long real QSOs**. Previously measured blind acquisition fails at −10 dB synthetic Gaussian wideband noise and severe +30 Hz adjacent QPSK interference.
- The blind candidate buffers **112 symbols**, representing ~3.58s QPSK31 and ~1.79s QPSK63 before selecting a frequency. Live processing latency and recovery after the initial buffer have not been profiled.
- These rows are **not** a population estimate, do not justify superiority claims over fldigi generally, and are not a reason to merge the prototype into production without additional tests.
- The first build on the pinned older fldigi source exposed an upstream benchmark `ofstream` C++ portability issue; the second build needed a virtual display. Earlier failed/empty receiver outputs were **excluded** from comparison and only the corrected, all-zero-exit run is scored.

## Permanent materials

- [Corrected successful GitHub Actions run **44932427015**](https://github.com/mbiehl66/SSB-Lab/actions/runs/44932427015); both QPSK31 and QPSK63 jobs succeeded.
- Full **40 individual decoded results** and complete raw text/log metadata: `experiments/digital/qpsk_20261121_matched_fldigi_results.json`
- Reproducible test generator and actual fldigi benchmark caller: `app/SSB_Speech_Lab_v4_2_0/tests/benchmark_qpsk_fldigi_matched.py`
- CI build and software-provenance environment: `.github/workflows/qpsk-fldigi-matched.yml`
- See blind frequency-acquisition report `experiments/digital/qpsk_20261121_blind_carrier_report.md` on the parent experimental branch.
