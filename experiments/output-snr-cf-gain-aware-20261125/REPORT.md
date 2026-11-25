# Gain-aware CF SNR benchmark, 2026-11-25

504 trials across two matched experiments: 216 + 144 speech mixtures and 72 + 72 controls; five distinct LibriSpeech speakers across experiments, six reused noises, -10/-5/0 dB, level4 and mask70 (Gaussian) or spectral70 (recorded interference), frontend off vs classic blanker + representative fixed bandpass/notches. Six-second preroll, five-second speech. Controls stationary/+6/+12 dB steps at 8 s. Actual CF blob ad00cf4a56c3964763800e3b8a7d23e3d275c6df verified. Instrument scalar gains and complex current/delayed Wiener coefficients, freeze on mixed input and apply to separate components including held-sample blanker and linear front-end. Reconstructed waveform matches actual CF after first second (max relative L2 error 3.204e-8); startup discrepancy excluded, score from 2s into speech or after step. Local truth is 2s separated 250–2950 Hz speech/noise ratio after CF, before restoration/limiter. Not a speech distortion metric. Observations at 100 ms; speech local pre-CF SNR >= -20 dB. MAE conditional on numerical estimate; false = noise-only SNR >= -5 dB.

| Initial method | Coverage % | MAE dB | False % |
|---|---:|---:|---:|
| Pause estimator | 10.76 | 4.17 | 1.39 |
| CF internal PSD | 100 | 12.62 | 100 |
| Internal PSD x2 | 100 | 8.80 | 95.30 |
| Independent stable PSD + actual gains/covariance | 69.35 | 2.70 | 15.56 |
| Independent PSD diagonal only | 69.35 | 2.80 | 15.93 |
| Oracle known residual noise | 99.18 | .46 | 0 |

6480 speech,4320 control observations. Stable pre-CF reference uses 4s (8 half-second blocks), CV .09, max/min 1.35, 30s expiry, uniform change guard. Apply scalar and complex delayed coefficients including reference covariance; predict residual noise, average over 2s, subtract from total. Internal CF noise estimate not calibrated.

| Follow-up method | Coverage % | MAE dB | False % |
|---|---:|---:|---:|
| Pause | 12.11 | 4.03 | 1.85 |
| Independent PSD | 66.78 | 2.41 | 17.15 |
| PSD + pre-CF SNR >= -12 dB | 61.16 | 2.25 | 1.90 |
| PSD + pre-CF SNR >= -10 dB | 56.11 | 2.09 | 1.85 |
| PSD x1.15 | 65.53 | 1.66 | 10.81 |
| PSD x1.15 + pre-CF SNR >= -12 dB | 60.74 | 1.54 | 1.67 |
| PSD x1.30 + pre-CF SNR >= -12 dB | 52.80 | 2.17 | 1.53 |
| PSD x1.50 + pre-CF SNR >= -12 dB | 43.17 | 3.21 | 1.44 |

4320 speech and 4320 control observations. Candidate x1.15/-12 dB: bias +.317 dB; 3.125% >6dB errors. Coverage/MAE by SNR -10:50.28/2.87; -5:66.67/1.32; 0:65.28/.74. By noise coverage/MAE/false: Gaussian 95.28/1.35/0; F1 88.61/1.26/.28; F2a 0/undefined/0; F3 96.67/2.44/9.72; solar1 0/undefined/0; solar2 83.89/1.01/0. Front off 60.69/1.54/.46, front on 60.79/1.54/2.87. False stationary 0, +6 step .69%, +12 step 4.31%. Existing F3 false 8.33%. Spectral70 coverage 1.50 -> 54.22%; level4 13.06 -> 60.51%. Candidate parameters selected on follow-up set, not independent validation. Missing 20 saved rows rerun and merged; verified 216 unique trials x19 methods; initial 288 x8. Archive SSB_CF_gain_aware_SNR.zip contains exact instrumented replay, summaries and trial results. No live code or labels changed. Recommend experimental CF-specific estimator, not production promotion; retain temporal bypass/DPDF meter. No gain restoration, limiter, production trackers, v3 blanker, other chain order or cold-start validation. Correlated observations and reused noises. Residual F3 level-step issue requires work.
