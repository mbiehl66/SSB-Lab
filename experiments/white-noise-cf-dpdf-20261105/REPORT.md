# SSB Speech Lab: clean single-speaker Gaussian noise, CF → DPDFNet-2 exploratory sweep

**Date:** 5 November 2026. **Status:** development-only two-speaker pilot; do not promote a per-SNR winner to a live preset. Not real HF recordings.

## Signal and scoring
Two disjoint narrated LibriSpeech dev-clean utterances, speaker 174 (45 reference words) and speaker 2078 (41 words), with same-speaker 10-second warm-up. One target speaker plus deterministic 250–2950 Hz bandlimited Gaussian noise; input SNRs −10, −7.5, −5, −2.5, 0, +2.5, +5, +10 dB. Clean speech is bandlimited **once** before mixing and no receiver front-end is reapplied.

The original offline conventional stages run in fixed order: multiframe Wiener → time-frequency soft mask → spectral suppressor. Profile notation W/M/S in percent: 0/0/0, 0/5/35, 0/10/45, 2/10/50, 5/15/55, 5/15/25, 5/30/65. DPDFNet-2 genuine 8 kHz ONNX model used at its native model rate. Tested unrestricted DPDF and *experimental* phase-preserving post-model magnitude floors at 20 and 25 dB below the corresponding CF input; these caps are **not** identical to app sliders. Audio was delay-aligned (observed 640 samples at 16 kHz = 40 ms) prior to scoring.

Faster-Whisper base.en, offline, fixed deterministic decoding, word-level edit distance against reference (including insertions). Pooled WER is total errors / 86 words; two speakers are not independent per-SNR replicates. Clean-reference SI-SDR is descriptive, **not** an audibility or background-noise metric. No listener evaluation of musical noise in this run.

Some earlier direct-ASR CSV rows were displaced by intermittent file snapshot updates; numeric scores were recovered by matching the end-to-end processing log against available CSV rows. `all_observations.csv` records `source=run_log` where the full hypothesis transcript is unavailable. Do not claim a fully reconstructable ASR hypothesis archive for those rows.

## Matched WER (%) — best among tested *within* each SNR (selection biased)

| SNR | No filter | Best direct DPDF (0/0/0 input) | Best tested CF → DPDF | CF W/M/S at apparent hybrid minimum |
|---:|---:|---:|---:|---|
| −10 | 105.81 | 91.86 | 86.05 | 0/5/35 |
| −7.5 | 101.16 | 81.40 | 81.40 | 5/15/25 |
| −5 | 96.51 | 70.93 | 67.44 | 5/15/25 |
| −2.5 | 79.07 | 63.95 | 60.47 | 0/5/35 (tied with 5/15/25) |
| 0 | 58.14 | 43.02 | 34.88 | 5/15/25 |
| +2.5 | 26.74 | 19.77 | 25.58 | 5/15/25 |
| +5 | **10.47** | 17.44 | 16.28 | 5/15/25 |
| +10 | 5.81 | 4.65 | 4.65 | 5/15/25 |

These are *per-SNR minima selected on the same speakers*, not held-out WER estimates. Differences of 1.16 percentage points equal one additional ASR error. WER over 100% reflects insertions.

## Interpretation

1. At SNR ≤ 0 dB, the best tested joint CF/DPDF settings often achieve lower WER than direct DPDF on this tiny development set, but the advantage is inconsistent and cannot be generalized without new speakers.
2. The stronger 5/30/65 setting was **not** the best joint WER combination at any SNR. This is consistent with, but does not prove, the hypothesis that mask 30% contributes excessive speech modulation/underwater artifacts. We did **not** obtain formal listener judgments for musical noise.
3. Reducing the mask while increasing spectral power does not guarantee lower WER: the lowest-mask alternative 0/5/35 sometimes wins, yet 5/15/25 often does better. Joint optimization of Wiener/mask/spectral and DPDF ceiling is required.
4. At +5 dB, raw speech WER (10.47%) beats every tested DPDF configuration (the best is 16.28%). Consequently DPDF should not be automatically enabled at that SNR based on SI-SDR gains alone. At +10 dB, direct DPDF improves by **one word** versus raw (4.65% vs 5.81%), too little to establish a benefit.
5. The input signals are synthetic Gaussian hiss. Real receiver noise can be colored, impulsive, or nonstationary; these conclusions are a **control** and cannot replace a separate test using verified speech-free real HF recordings.

## Next validation gate

Freeze a compact set of CF presets (0/0/0; 0/5/35; 0/10/45; 5/15/25; optionally 2/10/50) and DPDF attenuation caps (20/25 dB, unrestricted), then evaluate on *new speaker-disjoint LibriSpeech dev-clean voices and independent Gaussian noise seeds*. Report pooled and speaker-level WER, SI-SDR and silence-only noise attenuation for every SNR, plus listening comparisons for speech continuity / watery artifacts. Use the same unfiltered-mixture baseline. Do not tune against the final `test-clean` split. Hold out noisy real HF receiver samples until confirmed speech-free, and do not use RNNoise.

## Reproduction

The reproducible mixture generator is in [datasets/single-speaker-ssb-gaussian-20261105](../../datasets/single-speaker-ssb-gaussian-20261105). Model/ASR assets remain external to Git. The project conversation contains the complete experiment and listening archives, including the exact `run_joint.py` and `run.log` used to obtain scores. Git `summary.csv` contains the numerical score table; original source WAV/FLAC assets are not in GitHub.

## Speaker-disjoint validation (four additional dev-clean speakers)

Frozen per-SNR hybrid combinations were selected on speakers 174/2078 **before** running four independent speakers 84, 251, 1462 and 6319. Each SNR has 183 reference words across these four voices. The direct-DPDF 20 dB and 25 dB ceilings were also prespecified as fixed reference alternatives; these are not a tuned per-SNR winner. The additional low-mask/high-spectral `0/10/45 + DPDF cap20` hypothesis was prespecified at −5, 0 and +5 dB, but it did not show a consistent advantage.

| SNR | Unfiltered WER | Direct DPDF cap20 | Direct DPDF cap25 | Frozen hybrid W/M/S, cap | Frozen hybrid WER |
|---:|---:|---:|---:|---|---:|
| −10 | 100.00% | 99.45% | 97.27% | 0/5/35, 25 | 104.92% |
| −7.5 | 100.00% | 86.34% | 87.43% | 5/15/25, 20 | 96.17% |
| −5 | 99.45% | 83.61% | 86.34% | 5/15/25, 20 | 83.06% |
| −2.5 | 92.90% | 71.04% | 65.57% | 0/5/35, 25 | 75.96% |
| 0 | 69.95% | 55.19% | 54.10% | 5/15/25, 20 | 56.83% |
| +2.5 | 62.30% | 46.45% | 44.81% | 5/15/25, 20 | 45.90% |
| +5 | 49.73% | 33.33% | 33.33% | 5/15/25, 25 | 38.80% |
| +10 | 21.86% | 17.49% | 15.85% | 5/15/25, 25 | 20.22% |

**Decision after independent validation:** Do not make CF→DPDF mandatory. The CF hybrid's apparent development-set advantage fails to transfer at seven of eight SNRs; the −5 dB advantage is just one fewer word error in 183. Continue using direct DPDF as a baseline and investigate CF as an SNR/comfort-conditional option under perceptual tests and a substantially larger test set. These four speakers are still not a production-quality held-out `test-clean` evaluation.

Files: `confirmation.csv` (all 216 individual inference/ASR outputs with transcripts), `confirmation_summary.csv` (pooled WER, SI-SDR), and `INDEPENDENT_SPEAKERS.md` under the dataset directory.
