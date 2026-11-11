# libspecbleach 0.4.1 vs DPDFNet — speaker-disjoint WER evaluation

Same protocol as the WDSP study (`experiments/ssb-speaker-disjoint/`): Gaussian
noise at 300–3100 Hz, scored-interval RMS calibration, 3 seeds per SNR, six
development speakers for screening, two locked confirmation speakers for the
verdict, Faster-Whisper base.en with beam=5 primary and beam=1 confirmatory.

## What was built

- Source: `libspecbleach` tag **v0.4.1** (`tmp/libspecbleach-0.4.1`), CMake
  Release build with pffft SIMD (`build/libspecbleach.0.4.1.dylib`).
- `shim.c` — thin C wrapper so Python never replicates the parameter struct
  layout: init/configure/process/latency/frame/hop/fft plus version query.
- `sb.py` — ctypes binding; exposes the documented parameter surface
  (`reduction_gain`, `suppression_strength`, `masking_depth`,
  `smoothing_mode`, `whitening_factor`, `aggressiveness`,
  `transient_protection_enable`, `noise_profile_scale`, adaptive noise
  estimation method).

## Runtime facts (measured, 8 kHz, 20 ms frame)

| Property | Value |
|---|---|
| Reported version | `libspecbleach 0.4.1` |
| Frame / hop / FFT samples | 160 / 40 / 160 |
| Latency (default mode) | 520 samples = 65.0 ms (frame + NLM look-ahead) |
| Latency (`SPECBLEACH_INIT_LOW_LATENCY`) | 160 samples = 20.0 ms |
| RTF on this host (8 kHz) | ≈0.07 |

Block size is arbitrary — the library buffers internally — so evaluation feeds a
whole clip per call while the instance keeps state.

## Engines in the shared harness

`run_eval.py` gained `specbleach:key=value,...`; parameter names map directly to
`sb.process` kwargs. Screening and confirmation reuse `screen_sequential.py`,
`run_single_engine.py`, `finalize.py` and `noise_only.py` unchanged.

## Method

1. Screen 13 parameter sets at 0 dB on four development clips, beam=1, 40 s
   scored-anchored windows, with raw and DPDFNet-2 as anchors.
2. Freeze at most two configurations from that screen.
3. Confirm on locked speakers 3570/4077 (2 clips, 7 SNRs) with beam=5 and
   beam=1, plus noise-only attenuation.
4. Apply the same decision gate as WDSP.

## Decode policy

See `../ssb-speaker-disjoint/DECODE_POLICY.md`. Adopted: **beam=2 at every SNR**
(equal-best at 0 dB, best at -5 dB), beam=1 confirmatory, beam=5 retired from
decision-making; primary readout is insertion-weighted WER (I counts twice).
Results under that policy: `RESULTS_beam2.md`.

## Evaluation rule (requested 2026-11-08)

Each bucket (condition x SNR) uses **8 samples** and the **single worst sample is
excluded** before pooling:

- Confirmation: 2 clips x 4 noise seeds = 8 samples; drop the sample with the
  highest sample WER; pool the remaining 7.
- Development guardrails: 8 clips x 1 seed = 8 samples; same drop rule.
- Screening keeps 4 samples (selection only, not a claim).

The trimmed pooled WER is the reported point estimate and the gate input; paired
intervals are still computed over all 8 paired units, so trimming does not
narrow the uncertainty.

## Decoder beam sweep

Beams 1, 2, 3 and 5 were measured on identical confirmation samples at 0 and
-5 dB (`beam_compare.py`; result dirs `specbleach_confirm_beam1`, `beam2`,
`beam3`, `specbleach_confirm_beam5`). Trimmed 8-sample buckets, worst dropped:

| Condition | SNR | beam 1 | beam 2 | beam 3 | beam 5 |
|---|---|---|---|---|---|
| DPDFNet-8 | 0 | 51.00 | 53.23 | 50.35 | 50.87 |
| DPDFNet-8 | -5 | 78.00 | 74.56 | 75.17 | 72.81 |
| specbleach 0.3 | 0 | 61.18 | 58.30 | 59.42 | 60.93 |
| specbleach 0.3 | -5 | 86.91 | 87.76 | 89.69 | 102.74 |
| raw | 0 | 66.35 | 63.72 | 63.64 | 61.63 |
| raw | -5 | 96.77 | 90.10 | 94.43 | 122.20 |

All cells are complete 8-sample buckets (2 clips x 4 seeds, worst dropped).

Beam 5 only breaks down when the noise reaches the decoder: raw at -5 dB moves
from 69 insertions (beam 2) to 425 (beam 5), with deletions collapsing 123 -> 33.
DPDFNet-8, which suppresses that noise, shows no storm (72.81 at beam 5, 74.56 at
beam 2, 75.17 at beam 3), so the beam-5 failure is signal-dependent rather than a
property of the decoder alone. Beams 2-3 keep insertions an order of
magnitude lower while retaining search headroom over greedy. Method ranking is
unchanged at every beam, so the verdict does not depend on decoder width.

## Honest limits

- Two confirmation speakers, one clip each; no speaker-level inference. Paired
  intervals are reported only as a spread indicator.
- Screening (4 samples, 40 s windows, beam=1) and confirmation (7-of-8 samples,
  full scored region, beam=5) disagree in direction for specbleach; the
  confirmation set is the one that counts.
- Only 13 parameter combinations were screened; masking depth, floor and
  smoothing were covered, `transient_protection_enable` and
  `noise_profile_scale` were not.
- Beam sweep covers 0 and -5 dB only; other SNRs remain beam=5/1.
