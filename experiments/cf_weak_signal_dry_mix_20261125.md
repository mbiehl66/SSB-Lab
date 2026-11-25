# CF single-filter dry mix for weak-signal presence — 2026-11-25

User objective: keep mask/spectral 70/0 and 0/70 fixed; choose only the dry fraction to avoid missing weak stations, not necessarily to optimize WER.

## Experiment
56 matched 60 s mixtures, each containing four 2 s speech bursts at 12,24,36,48 s and ten 2 s noise-only scoring windows. Four speakers reused from the earlier wet/dry experiment, split into two development speakers (Gaussian, furnace, solar; 24 mixtures) and two held-out speakers (Gaussian, furnace2, solar2, fluorescent; 32 mixtures). Nominal SNR -15/-10/-5/0 dB, burst RMS 0.05, noise scaled over whole recording, with repeated recorded noise as needed. Fixed current offline CF chain, Wiener disabled, no DPDF, AGC, specialized blanker or controller. Mix sample-aligned raw and filtered audio. Profiles raw and each single filter at 0/5/10/15/25/40% dry. v7 CNN-GRU applied to 8 kHz resampled output with continuous GRU, 32 ms features/20 ms hop and trailing five-frame mean; each window scored by maximum smoothed probability. Audit verified 728 profile-mixture rows, no duplicates/nonfinite values, exact raw acoustic baseline. Threshold for matched-FPR analysis selected retrospectively on held-out quiet windows; separate frozen development threshold evaluation also reported. This is an offline detector proxy, not human audibility, not production parity, and not evidence of reliable weak-station detection. No new independent speakers beyond the prior experiment, no formal inference, noise captures not independently speech-certified.

## Held-out weak SNRs (-15/-10/-5), 96 bursts and 240 negative windows per profile

| Profile mask/spectral | Dry % | Recall at 5% FPR % | Recall frozen % | Frozen FPR % | AUROC | Speech loss dB | SNR gain dB | Speech-matched pause reduction dB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Bypass | 100 | 5.2 | 26.0 | 18.3 | .645 | 0 | 0 | 0 |
| 70/0 | 0 | 12.5 | 12.5 | 4.6 | .689 | 1.24 | 1.33 | 1.23 |
| 70/0 | 5 | 12.5 | 12.5 | 4.6 | .686 | 1.18 | 1.24 | 1.15 |
| 70/0 | 10 | 12.5 | 12.5 | 5.4 | .683 | 1.11 | 1.15 | 1.07 |
| 70/0 | 15 | 12.5 | 12.5 | 6.7 | .680 | 1.05 | 1.07 | 1.00 |
| 70/0 | 25 | 12.5 | 12.5 | 7.9 | .675 | .93 | .92 | .85 |
| 70/0 | 40 | 10.4 | 12.5 | 9.2 | .667 | .74 | .70 | .65 |
| 0/70 | 0 | 14.6 | 16.7 | 7.5 | .750 | 6.33 | 3.46 | 2.56 |
| 0/70 | 5 | 15.6 | 15.6 | 4.6 | .735 | 5.93 | 2.88 | 2.22 |
| 0/70 | 10 | 13.5 | 16.7 | 7.1 | .725 | 5.54 | 2.39 | 1.90 |
| 0/70 | 15 | 13.5 | 16.7 | 7.9 | .718 | 5.15 | 1.99 | 1.61 |
| 0/70 | 25 | 11.5 | 16.7 | 10.8 | .705 | 4.39 | 1.40 | 1.15 |
| 0/70 | 40 | 10.4 | 13.5 | 9.6 | .685 | 3.35 | .84 | .69 |

Matched-FPR recall is retrospective; frozen thresholds are global across all development SNRs. Acoustic metrics are descriptive averages, using estimated same-mask source separation and no output-level matching except subtracting speech attenuation from pause attenuation. For 70/0, 0–5% dry is a sensible candidate; for 0/70, 5% dry is a candidate, not an established optimum (one extra detection in 96 vs no dry; AUC and SNR gain favor fully wet). No evidence of benefit from large dry fractions. Human listening with matched noise and playback levels required, especially given low absolute recall. No production code changes.
