# Full384 no-QSB continued training: 1,520-update independent WRR audit and expanded fourth pass

**Dated 2026-11-08.** Research model: **2,884,769-parameter RNNoise topology, custom 8-kHz features**; *not* original pretrained stock Xiph RNNoise. Separate original gain/VAD (`legacy`) and asymmetric speech-preserving (`asymmetric`) objectives, full continuous **20-second BPTT**.

## Third-pass training completion

Both branches were continued from saved 1,120-update checkpoints to **1,520 total optimizer updates** (400 further updates each; batch size 2) with the same ordering of **800 new non-fading 20-second mixtures**. Mixes came from the original **500 train-split source utterances** with independent Gaussian noise. Original model and optimizer parameters, QSB-disabled labels, learning rate 0.0003 and clip length were preserved. Both exact optimizer+weight checkpoints, with 400-entry per-update history and dataset hash checks, were verified as complete:

- `legacy_1520.pt`, SHA-256 `d9a0326724b87aa5d7e0bd0298f48a0b83696e849bdb29e418e86b2682c3447c`.
- `asymmetric_1520.pt`, SHA-256 `9cf0a9650bd1a5cf88f8c98709179a1e9829bc5777b24643162fc5a19278277e`.

## Matched independent eight-speaker WRR at four no-QSB SNRs

Eight held-out LibriSpeech `test-clean` speakers (908, 7176, 7729, 8224, 8230, 8455, 8463, 8555), 32 acoustic conditions; 4-second noise-only pre-roll. Raw and DPDF outputs unchanged from prior comparison. Each RNNoise variant has **identical causal frequency-adaptive gain floor**. Whisper `base.en`, beam **2**, VAD off, no context carryover. Same eight speakers and noise waveforms across processors and checkpoints.

**All eight speakers: WRR (%), higher better**

| SNR | Raw | DPDF | Legacy 1,120 | Asym 1,120 | Legacy 1,520 | Asym 1,520 |
|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 2.62 | 8.85 | 8.03 | 7.05 | 9.18 | **10.00** |
| −5 dB | 11.64 | 20.49 | 23.44 | 23.61 | 22.30 | **23.93** |
| 0 dB | 39.67 | **47.38** | 44.43 | 46.72 | 45.25 | 43.61 |
| +5 dB | 66.89 | 65.08 | 65.08 | 67.21 | 67.70 | **69.51** |

**All eight speakers: WER (%), lower better**

| SNR | Raw | DPDF | Legacy 1,120 | Asym 1,120 | Legacy 1,520 | Asym 1,520 |
|---:|---:|---:|---:|---:|---:|---:|
| −10 dB | 102.30 | 142.79 | 123.61 | 114.10 | 132.46 | **96.72** |
| −5 dB | 120.33 | 108.52 | 120.98 | 103.28 | **94.92** | 110.33 |
| 0 dB | 72.13 | 65.90 | 66.39 | 66.72 | **63.44** | 64.75 |
| +5 dB | 40.82 | 41.15 | 41.48 | 41.15 | 37.54 | **36.72** |

**Own highest-WER excluded 7/8: WRR (%)**

| SNR | DPDF | Legacy 1,520 | Asym 1,520 |
|---:|---:|---:|---:|
| −10 dB | 9.18 | 9.23 | **10.30** |
| −5 dB | 22.26 | **23.78** | 22.46 |
| 0 dB | **51.32** | 50.38 | 47.93 |
| +5 dB | 68.61 | 70.86 | **71.80** |

Own-worst-score exclusions may differ by model; model-effect conclusions should rely on the **all-eight or strictly paired seven** instead.

**All-eight paired bootstrap (5,000 speaker-cluster draws, exploratory unadjusted 95% intervals):**

| Comparison | −10 dB WRR Δ (pp) [CI] | −5 dB | 0 dB | +5 dB |
|---|---|---|---|---|
| Asym 1,520 minus Asym 1,120 | +2.95 [−0.51,+6.52] | +0.33 [−3.31,+4.17] | −3.11 [−8.53,+1.41] | +2.30 [+0.00,+4.32] |
| Legacy 1,520 minus Legacy 1,120 | +1.15 [−2.43,+4.50] | −1.15 [−3.34,+0.94] | +0.82 [−2.31,+3.65] | +2.62 [+0.17,+5.36] |
| Asym 1,520 minus DPDF | +1.15 [−0.80,+3.20] | +3.44 [−3.74,+10.58] | −3.77 [−8.66,+1.43] | +4.43 [+0.94,+8.13] |

**Interpretation:** The 1,520 asymmetric model has the largest point-estimate WRR at −10, −5 and +5 dB in this single set; it still loses at 0 dB to DPDFNet. It improved WRR and markedly reduced WER at −10 relative to its own 1,120 checkpoint, but its 0-dB WRR **deteriorated**. These are eight speaker clusters and one noise seed per cluster; plus many prior experiments inspected on these same voices. The bootstrap intervals are **descriptive**, not independent population-level evidence. WRR does **not** count inserted words; WER and original S/D/I transcripts are required.

## Fourth pass: more original speech, not merely repeated mixtures

The prior three mixture sets sampled from **500 of the 1,333 available train-split utterances**. A newly generated fourth 800-example no-QSB set draws from **all 1,333 original train-split Opus utterances**, retaining the exact 32 training speakers, with *no* validation/test-speaker leakage, fresh noise RNG seeds 20481108–20481907, randomized 20-second speech combinations, and nominal training SNR −15 to +6 dB. All 800 mixture seeds were verified unique; feature hashes, source-members hash and train/validation partition are recorded in `epoch4_nofade_manifest.json`. The two loss arms are continuing **matched** from the saved 1,520-update checkpoints with optimizer state, four-second analysis notwithstanding, full 20-second BPTT, batch 2, LR 0.0003, toward 1,920 total optimizer updates.

**Caution:** More mixtures are **not** more original speakers. No claim of improvement from this fourth pass should be made before matching it to held-out WRR and WER. These experimental checkpoints do not authorize replacing the deployed DPDFNet. Stock pretrained Xiph RNNoise remains outside this custom-network comparison.

[Prior independent speaker benchmark](INDEPENDENT_1120_WRR_AND_THIRD_PASS.md) | [No-QSB four-SNR protocol](NOQSB_4SNR_PROTOCOL.md) | [General ASR protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).
