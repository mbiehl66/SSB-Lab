# SSB Speech Lab: RNNoise gain smoothing, onset protection and pitch adjustment

**Experiment completed 7 November 2026. Stage: exploratory, speaker-disjoint confirmation. Live SSB Speech Lab settings unchanged.**

## Research question

Can modifying the internal suppression response of pretrained RNNoise make it achieve lower transcript WER than DPDFNet-2 on identical narrowband SSB noisy speech, especially at input SNR below +6 dB? The focus is **WER**, not maximum background attenuation. No conventional Wiener/time-frequency mask/spectral suppression precedes either neural system.

## Implementation and controls

The provided `pyrnnoise` 0.4.5 wheel supplies genuine Xiph RNNoise pretrained weights in a 48 kHz native library. `librn_gain_hook.so`, built from `rn_gain_hook.c`, intercepts the pretrained network's **32 neural band gains**, before pitch enhancement and native synthesis. The original neural model and recurrent state are **unchanged**. The native stock path is bit-for-bit identical to the baseline in a known waveform hash test, and the changes were tested in isolation.

Native RNNoise uses a fixed 0.6 gain-decay cap; the supplemental experiment applies `g_new=max(g_RNN, 0.80*g_prev)` before pitch filtering, retaining immediate gain increases. This is a **release/attenuation-decay** change, not a trainable neural attack parameter. A modified-onset condition uses a strictly causal detector based on native RNNoise VAD and noisy-signal energy rise; it adds a 0.25 neural-band gain floor for four 10-ms frames in roughly 300–3400 Hz. The detector uses RNNoise VAD on the exact same noisy input, **not an oracle speech onset**. Pitch-enhancement strength is tested at 1.0 (stock), 0.5 (frozen confirmation), and 0.0 (development only).

**Real-time qualification:** The causal onset schedule is precomputed in a stock-RNNoise first pass and applied in a second pass for research. No future input samples inform onset detection, but this implementation requires an offline second pass and must not be described as a tested real-time one-pass solution. Production would need a native single-pass detector with latency measurements.

## Dataset, scoring, split

Two LibriSpeech `dev-clean` development narrators (`2035`, `2086`) and two distinct prespecified confirmation narrators (`2277`, `7976`). Each narrator contributes several clean utterances concatenated into approximately 40–50 seconds, with a five-second noise-only lead-in and known concatenated reference transcript. A single 300–3100 Hz band-pass is applied; deterministic Gaussian or actual supplied solar interference is mixed at nominal −10, −5, 0 or +5 dB SNR. Identical mixed waveforms, bandpass, input level, speech transcript, ASR settings and WER alignment for each system in a matched condition. DPDFNet-2 uses the supplied genuine 8 kHz ONNX weights. Faster-Whisper `base.en`, beam 5, deterministic decoding, no ASR VAD, punctuation-free word edit distance; WER = (S + D + I)/N. Warm-up/noise is processed before ASR scoring. SNR labels are nominal full-recording speech/noise RMS ratios, not guaranteed local instantaneous SNR.

Eight matched validation conditions, **268 words per noise/SNR**, **2,144 word instances per processing system**. These validation speakers were not used to select parameters; all three modified RNNoise configurations were frozen before validation.

## Independent confirmation WER (%) — lower is better

| Noise | SNR (dB) | Raw | DPDF | Stock RN | Smoother 0.80 | Pitch 0.50 | Smoother + onset 0.25 + pitch 0.50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Gaussian | -10 | 170.1 | 95.1 | 110.1 | 173.5 | 110.4 | 134.0 |
| Gaussian | -5 | 200.4 | 72.4 | 104.1 | 92.5 | 108.6 | 99.3 |
| Gaussian | +0 | 53.0 | 53.4 | 70.5 | 66.4 | 73.1 | 69.0 |
| Gaussian | +5 | 24.6 | 20.9 | 41.4 | 42.9 | 39.9 | 39.6 |
| Solar | -10 | 123.9 | 61.9 | 133.2 | 113.4 | 105.2 | 136.2 |
| Solar | -5 | 60.8 | 33.6 | 78.0 | 75.0 | 78.7 | 75.7 |
| Solar | +0 | 20.1 | 15.3 | 42.5 | 36.2 | 42.2 | 35.1 |
| Solar | +5 | 10.8 | 10.4 | 18.3 | 19.0 | 19.4 | 17.2 |

Pooled descriptive WER over all eight validation conditions:

| Configuration | S | D | I | Errors | Reference words | WER |
|---|---:|---:|---:|---:|---:|---:|
| DPDFNet-2 | 825 | 59 | 89 | 973 | 2144 | 45.38% |
| Stock RNNoise | 1277 | 91 | 235 | 1603 | 2144 | 74.77% |
| RNNoise smoothing .80 | 1144 | 196 | 319 | 1659 | 2144 | 77.38% |
| RNNoise pitch .50 | 1222 | 174 | 152 | 1548 | 2144 | 72.20% |
| RNNoise smoothing + onset + half pitch | 1214 | 131 | 279 | 1624 | 2144 | 75.75% |
| Raw audio | 1021 | 124 | 634 | 1779 | 2144 | 82.98% |

**Result:** DPDFNet-2 has lower pooled WER than every tested RNNoise configuration at all eight noise/SNR anchors in the confirmation set. It is not evidence that no possible RNNoise retraining or architecture modification can outperform DPDFNet-2. The small two-speaker confirmation is descriptive, not a powered inferential study. A few conditions have WER greater than 100% due to ASR insertions and repetitions; edit components and complete hypotheses are retained in CSVs.

## Noise-only false triggers and attenuation

A 25-second segment of only synthetic Gaussian or recorded solar noise was processed at each nominal SNR, with the same causal detector. Numbers below describe **quiet-region attenuation**, not during-speech SNR or perceived readability.

| Noise | SNR (dB) | Detected false onsets | Stock attenuation (dB) | Smoothing+onset+half-pitch attenuation (dB) |
|---|---:|---:|---:|---:|
| Gaussian | -10 | 0 | 41.3 | 35.0 |
| Gaussian | -5 | 0 | 36.8 | 32.5 |
| Gaussian | +0 | 0 | 34.1 | 30.5 |
| Gaussian | +5 | 0 | 32.0 | 29.4 |
| Solar | -10 | 0 | 41.2 | 30.7 |
| Solar | -5 | 0 | 42.1 | 30.7 |
| Solar | +0 | 0 | 43.6 | 30.7 |
| Solar | +5 | 0 | 42.3 | 30.8 |

The revised detector produced zero triggers in these eight 25-second noise-only tests, but the extra smoothing still reduced quiet attenuation by 2.5–12.9 dB, because it lifts decaying neural gains even without an onset. This is an undesirable comfort tradeoff unless WER improves materially. It did not do so on the held-out data.

## What was learned from the development sweep

The naive detector with simple native RNNoise VAD crossings at 0.35 generated dozens of interventions per 45-second noisy sample and sometimes severe ASR hallucinations. The selective detector reduced interventions and noise-only false positives, but its WER remained inferior to DPDF. The same happened with 50% and 0% pitch strength on the development recordings, although isolated samples did improve. Selected settings must not be cherry-picked from a few favorable samples. In the dev-only pooled conditions, DPDF WER was 43.34%, stock RNNoise 65.55%, supplemental smoothing 64.82%, pitch 0.5 75.46%, pitch 0.0 70.56%, and smoother+onset+pitch 0.5 69.78%. These means are descriptive and should never replace per-SNR decisions.

## Limitations and next gate

Only two independent confirmation voices and one real solar recording; no separate furnace, impulsive QRN, CW, or adjacent-speech confirmation. One ASR checkpoint is used and is vulnerable to insertions. Native onset scheduling was two-pass offline, not tested in the live Raspberry Pi application. No comparative listener rating of consonant intelligibility or latency was obtained. The current DPDF comparator is the supplied standard ONNX model, not every possible optimized DPDF checkpoint/profile.

**Decision: Do not replace DPDF with any tested RNNoise gain-smoothing/onset/pitch combination.** It is reasonable to test a radio-specific RNNoise retraining strategy with frequent noise→speech transitions, fricative/stop-consonant onset weighting, narrowband SSB and multiple HF noise families, then re-evaluate frozen WER by SNR on new narrators. That is a research hypothesis, **not an observed improvement**. No live settings or model weights were changed.

## Provenance

- `results/development_by_snr.csv`, `results/confirmation_by_snr.csv`, `results/confirmation_vs_dpdf.csv`: recomputed from S/D/I integer counts.
- `holdout/observations.csv`: all 96 confirmation records with reference and ASR hypothesis; `development*/observations.csv`: development.
- `rn_gain_hook.c`, `run_causal.py`, `summarize.py`, `test_causal_native.py`, `make_listening.py`, `noise_false_triggers.py`: reproducibility.
- `noise_only_gaussian.json`, `noise_only_solar.json`: noise-only tests.
- SHA256 RNNoise native library (pretrained): `de5120abce147a72ba343296744ae7cc0a97298e19307c7d3f01cce8c34b18ff`.
- SHA256 DPDFNet-2 ONNX: `6218f1dbd6e4bac5768c63b7d899fe7b84b3788f2a35c4e246d4ab0946165c5d`.
- Xiph source: https://github.com/xiph/rnnoise/blob/main/src/denoise.c