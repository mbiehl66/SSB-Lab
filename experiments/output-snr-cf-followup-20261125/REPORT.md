# CF output meter follow-up (2026-11-25)

288 trials: 216 speech mixtures (three speakers, six noises, -10/-5/0 dB, level4 and noise-specific CF, front-end off or classic blanker plus representative bandpass/static notches), 72 controls (stationary/+6/+12 dB noise step). 6480 speech and 4320 control observations per method. Six-second noise preroll. Reference contrast uses known output noise power from 4–6 seconds; not residual noise during speech. Errors conditional on defined contrast and valid estimates. False = noise-only estimate >= -5 dB.

| Reference | Availability % | Contrast MAE dB | False % |
|---|---:|---:|---:|
| Current 4s CV .09 | 10.76 | 1.77 | 1.39 |
| 4s CV .12 | 15.26 | 1.53 | 7.92 |
| 4s CV .15 | 19.88 | 1.47 | 11.55 |
| 4s CV .20 | 22.67 | 1.32 | 19.95 |
| 4s CV .25 | 23.41 | 1.21 | 20.90 |
| 4s CV .35 | 24.10 | 1.26 | 22.25 |
| 2s CV .09 | 27.95 | 1.41 | 21.90 |
| 2s CV .15 | 32.28 | 1.04 | 36.60 |

Known pause reference yields positive excess on only 3311/6480 frames (51.10%). Current coverage: level4 379/3240, mask70 318/540, spectral70 0/2700 (profile and noise type confounded).

Additional 108 trials: 72 mixtures from two other speakers, 36 controls; same six noises, SNRs; front off+level4 or front on+noise-specific profile. Actual raw-input CNN-GRU v7, aligned causal replay. 2160 speech and 2160 control frames per method. Short reference only if no stable reference exists, raw VAD <= threshold throughout window plus 300ms preceding context. Speech confirmation requires >=25% of last 20 raw probabilities >=.5.

| Method | Availability % | MAE dB | False % |
|---|---:|---:|---:|
| Baseline | 9.86 | .78 | 6.20 |
| Baseline+speech confirmation | 6.06 | .54 | 0 |
| 2s unguarded supplementary | 21.34 | 2.16 | 18.66 |
| 1s VAD .30 | 14.31 | 1.94 | 8.89 |
| 1s VAD .50 | 15.97 | 2.01 | 10.05 |
| 2s VAD .50 | 15.97 | 1.70 | 6.20 |
| 1s VAD .50+speech confirmation | 11.90 | 2.07 | 1.16 |
| 2s VAD .50+speech confirmation | 12.04 | 1.69 | 0 |

Decision: do not change meter runtime or labels. VAD gate reduces false readings in this sample but coverage remains poor. Next investigate gain-aware noise PSD estimation with known source components propagated through the same time-varying CF coefficients. Preserve independence from adaptive control and operation without VAD. Reused noises, correlated frames, development pilot, representative filters not production trackers, no gain restoration/limiter or live testing. Complete trial CSVs and reproduction scripts saved in conversation artifact SSB_CF_output_meter_followup.zip.
