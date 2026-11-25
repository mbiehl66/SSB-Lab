# CF wet/dry evaluation — 2026-11-25

## Audit
558 planned ASR decodes completed; no missing grid cells or validation errors. 18 exact repeated raw decodes in the two-stage development screen are counted only once in its combined summary (540 unique profile-mixture evaluations overall). Development: two speakers, three noise sources, -10/-5/0 dB, 14 configurations. Holdout: two new speakers, four noise sources, six frozen configurations, -10/-5/0 dB (144 decodes). Wide SNR: development speakers, four noises, six configurations, -15/+5/+10 dB (144 decodes). Four clean controls additionally gave WER 0–2.27%.

## Holdout pooled results

| Profile (mask/spectral @ % wet) | WER % | WRR % | SNR gain dB | Speech-matched pause noise attenuation dB | HF speech attenuation dB |
|---|---:|---:|---:|---:|---:|
| Raw | 60.53 | 41.05 | 0 | 0 | 0 |
| 70/70 @100 | 69.30 | 34.39 | 4.75 | 6.17 | 8.75 |
| 70/70 @50 | 59.56 | 41.67 | 1.12 | 1.14 | 3.28 |
| 70/70 @85 | 61.93 | 41.49 | 3.17 | 3.61 | 6.73 |
| 50/50 @100 | 63.77 | 38.60 | 3.41 | 4.10 | 6.58 |
| 35/35 @100 | 59.82 | 43.16 | 1.93 | 2.15 | 4.19 |

24 matched mixtures and 1,140 reference words per profile. All dB metrics are arithmetic means of paired changes. HF attenuation is an energy proxy, not phoneme classification.

## WER by input SNR (%)

| Profile | -15 dev-wide | -10 holdout | -5 holdout | 0 holdout | +5 dev-wide | +10 dev-wide |
|---|---:|---:|---:|---:|---:|---:|
| Raw | 99.16 | 93.16 | 62.11 | 26.32 | 8.99 | 2.53 |
| 70/70 @100 | 129.78 | 91.05 | 76.05 | 40.79 | 14.04 | 4.78 |
| 70/70 @50 | 146.91 | 93.68 | 59.74 | 25.26 | 11.24 | 2.25 |
| 70/70 @85 | 132.87 | 91.05 | 67.37 | 27.37 | 10.67 | 3.93 |
| 50/50 @100 | 174.16 | 91.58 | 64.47 | 35.26 | 12.64 | 3.09 |
| 35/35 @100 | 134.55 | 88.16 | 62.89 | 28.42 | 8.15 | 2.81 |

## Interpretation
A post-filter mix reduces damage relative to full-strength 70/70. It does not establish a compelling superiority to reducing the CF strengths themselves: 50% wet has 0.26 percentage-point lower pooled WER but 1.49 percentage-point lower WRR and 1.01 dB less speech-matched pause attenuation than fully wet 35/35. The 85% mix modestly outperforms fully wet 50/50 in WER/WRR with similar attenuation. At -15 dB recognition is practically absent and repetition insertions inflate WER. Do not use these results to claim reliable extreme-SNR recovery. Recommend 35/35 fully wet as a candidate mild CF default, with 70/70 @85 as a candidate stronger alternative, pending listening and independent validation. Retain optional bypass. No live software changes made.

## Limitations
Offline current CF mask→spectral; multiframe Wiener, blankers, comb filters, DPDF and QSO regulation disabled. Sample-aligned dry/wet mix before output gain. 16 kHz audio, 250–2950 Hz bandlimited speech, 60 s speech with 8 s noise tail, one scored passage after 35 s adaptation. Matched RMS before Whisper decoding. Four speakers total; repeated noise realizations across SNRs, not IID. Wide-SNR test reuses development speakers. Interference captures repeated as necessary and not independently certified speech-free. No human listening or live parity assessment. The 3 dB development selection criterion used unadjusted pause attenuation and is not a validated comfort threshold. All observations, transcripts, code, logs, and checksums are preserved in `CF_wetdry_20261125_complete.zip` in ChatGPT Library. Source audio and model weights are excluded.
