# Independent dev-clean eight-speaker confirmation of 1,520-update custom RNNoise (2026-11-08)

**Measured results, no QSB, four SNRs.** This set is separate from the earlier repeatedly evaluated test-clean speakers. It uses **eight LibriSpeech dev-clean speakers**: 1272, 1462, 1673, 1919, 1988, 1993, 2035, 2078. Verified zero overlap with training and validation speakers. Each speaker contributes roughly 24–38 seconds of complete original audiobook speech, assembled from 28 distinct dev-clean utterances across eight narrators. **612 reference whitespace-delimited words per SNR cell before ASR word normalization**. A 4-s noise-only lead precedes scored speech, using fresh fixed per-speaker Gaussian noise seeds (base 928745) and nominal SNR −10/−5/0/+5 dB. Noise scaling and all input audio are identical across comparators. 

All RNNoise versions use the existing **custom 8 kHz full384 topology and identical frozen causal gain-floor adaptation**; this is **not stock Xiph RNNoise**. ASR is faster-whisper base.en with **beam 2**, no VAD, no prompt carryover, 8→16 kHz recognition input. Primary **WRR** = (N−S−D)/N; secondary **WER** = (S+D+I)/N; insertion bursts are material at −10 dB.

## All eight independent speaker passages, WRR (%; higher better)

| SNR | Raw | DPDFNet-2 | RN legacy 1,520 | RN asymmetric 1,520 |
|---:|---:|---:|---:|---:|
| −10 dB | 3.59 | **10.78** | 8.33 | 6.21 |
| −5 dB | 20.26 | **34.15** | 26.80 | 24.02 |
| 0 dB | 47.39 | **58.99** | 52.29 | 50.65 |
| +5 dB | 71.73 | **73.69** | 72.39 | 71.41 |

## All eight WER (%; lower better)

| SNR | Raw | DPDFNet-2 | RN legacy 1,520 | RN asymmetric 1,520 |
|---:|---:|---:|---:|---:|
| −10 dB | 99.67 | **109.64** | 111.76 | 119.77 |
| −5 dB | 108.82 | **75.49** | 89.54 | 114.71 |
| 0 dB | 64.87 | **47.71** | 59.48 | 59.97 |
| +5 dB | 33.01 | **31.70** | 32.52 | 34.15 |

At −10 dB the smallest WER belongs to unprocessed audio (99.67%) while DPDF has the highest WRR; this discordance reflects the importance of ASR **insertions** and is *not* evidence of reliable intelligibility in severe masking.

## Paired, all-eight WRR changes relative to DPDF (pp), descriptive speaker-bootstrap intervals

| SNR | RN legacy minus DPDF [95% interval] | RN asymmetric minus DPDF [95% interval] |
|---:|---|---|
| −10 dB | −2.45 [−9.46,+3.40] | −4.58 [−10.96,+1.19] |
| −5 dB | **−7.35 [−10.12,−4.84]** | **−10.13 [−15.33,−4.45]** |
| 0 dB | −6.70 [−13.75,+0.69] | **−8.33 [−13.37,−2.69]** |
| +5 dB | −1.31 [−6.78,+6.20] | −2.29 [−7.76,+4.04] |

5,000 resamples, eight **speaker clusters**, multiple SNR contrasts not multiplicity-adjusted; descriptive, not confirmatory population inference.

## Interpretation

Despite the promising 1,520-update results on the earlier eight test-clean speakers, **DPDFNet outperforms both RNNoise models in all four SNR conditions on these entirely new narrators**. These measurements refute any claim that the 1,520-stage network generally surpasses DPDFNet, and justify further source-diverse training.

A matched **fourth** 800-mixture no-QSB training pass is underway, now incorporating **all 1,333 utterances from 32 train-clean training speakers**, up from 500 in prior mixture passes. Both original and asymmetric losses continue under full 20-second BPTT with identical data order and preserved AdamW states toward 1,920 total optimizer updates. **Performance of the 1,920 models is not yet scored or asserted in this file.**

Evaluation code/source audio/checkpoints and exact per-clip ASR transcripts, speaker IDs, input hashes and S/D/I metrics are preserved as local downloadable research artifacts, not GitHub binaries. [Previously reported 1,520 measurements](INDEPENDENT_1520_WRR_AND_FOURTH_PASS.md) should not be substituted for these fresh-speaker results. [WRR evaluation protocol](../../docs/ASR_EVALUATION_PROTOCOL.md).
