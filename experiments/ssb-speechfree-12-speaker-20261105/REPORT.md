# SSB Lab — 12-speaker, two-noise-family validation of CF→DPDF

**Date:** 2026-11-05. **Status:** completed independent-speaker **synthetic-noise** replication, with fixed algorithms and no post-hoc retuning. **Not:** validation on verified speech-free *recorded* HF receiver noise, not production setting approval, and not a retraining study.

## Hypothesis and decision rule

The preceding six-speaker bandwidth experiment suggested that a direct DPDFNet-2 baseline (CF 0/0/0) is usually safer than automatically applying CF first. Test this on more held-out speakers without modifying any parameter after seeing their output. User's objectives: **WER first at SNR ≤0 dB**, noise reduction second; at positive SNR, reduce noise with limited WER deterioration. Retain the user's concern that mask=30% may create a perceptually watery effect, but do **not** infer a perceptual outcome from WER or SI-SDR alone.

## Independent sample and synthesis

- 12 LibriSpeech **dev-clean** speakers not present in the preceding six-speaker bandwidth-development/validation set: **1673, 1988, 2035, 2086, 2277, 5536, 6295, 6313, 6345, 777, 7976, 8297**. One predetermined complete 30–75-word target passage per speaker, with a different same-speaker 10-s warm-up. No target or speaker is selected on WER.
- 412 distinct reference words per SNR, scored once with white noise and once with independently seeded colored noise. **824 scored word instances but only 12 independently sampled speaker clusters** per SNR; the two noise families are repeated measures, not independent speakers.
- One target voice plus randomly generated speech-free noise. Gaussian white noise and an approximately 1/sqrt(f) amplitude-shaped colored Gaussian condition. Noise has no recorded voice or co-channel speech. Independent seed rule: `20261105 + 97 * speaker_ID + (1000000 if colored else 0)`.
- 2.7 kHz (250–2950 Hz) passband, fourth-order zero-phase Butterworth; clean voice and generated noise are band-limited *once before mixing*. No extra receiver bandpass/blanker. SNR = 20 log10(RMS(clean target)/RMS(noise target)), measured **only after** the 2-s noise-only preamble + 10-s speech warm-up. SNR grid for this confirmation: **−5, 0, +5 dB**.
- Fixed common gain per matched input; no path-specific output normalization. All scored audio begins at 12 seconds. DPDF model explicitly selected as `dpdfnet2_8khz`, resampled to 8 kHz internally and returned to 16 kHz. Empirical alignment delay **640 samples = 40 ms** for all neural comparisons.
- Frozen conventional order: multi-frame Wiener → mask → spectral. Paths for white noise: raw 0/0/0; conventional 0/10/45 alone; conventional 5/30/65 alone; DPDF cap20 and cap25 on raw 0/0/0; CF 0/10/45 → DPDF cap20; CF 5/30/65 → DPDF cap20. Colored noise: matched raw, direct DPDF cap20, CF 0/10/45 → DPDF cap20. These candidates were identified before the new voices were scored, and **no setting was tuned on this sample**.
- The 20/25 dB ceilings are experimental post-model magnitude floors (not the application's own native suppression parameter). Offline Faster-Whisper `base.en`, fixed beam=1, temperature=0, VAD disabled. WER computed from reference/hypothesis via word-level Levenshtein distance. Insertions may yield WER >100%.

## WER (%), white noise (12 speakers, 412 reference words per SNR)

| SNR | Unfiltered | CF 0/10/45 alone | CF 5/30/65 alone | DPDF /20 | DPDF /25 | CF 0/10/45→DPDF /20 | CF 5/30/65→DPDF /20 |
|---:|---:|---:|---:|---:|---:|---:|---:|
| −5 | 110.68 | 96.84 | 99.03 | 84.71 | **80.34** | 85.92 | 87.38 |
| 0 | 78.64 | 69.42 | 67.96 | **60.44** | 61.41 | 64.32 | 73.06 |
| +5 | 35.19 | 38.11 | 47.57 | **30.58** | 31.07 | 31.31 | 43.45 |

The 25 dB direct cap is better than 20 dB at −5 dB on these white-noise cases (paired difference −4.37 percentage points, exploratory 95% speaker-cluster bootstrap interval [−7.99, −0.74]); it was **not** tested on the colored-noise replication and should not yet be chosen as a universal SNR preset.

## WER (%), colored noise (same 12 speakers, new independent noise, 412 words per SNR)

| SNR | Unfiltered | Direct DPDF /20 | CF 0/10/45→DPDF /20 |
|---:|---:|---:|---:|
| −5 | 100.49 | **82.52** | 88.11 |
| 0 | 75.00 | **57.28** | 67.23 |
| +5 | 34.95 | **30.34** | 37.86 |

## Paired combined white + colored, 12 speaker clusters

| SNR | Unfiltered | Direct DPDF /20 | CF 0/10/45→DPDF /20 | ΔWER hybrid minus direct, pp | 95% speaker-cluster bootstrap interval |
|---:|---:|---:|---:|---:|---:|
| −5 | 105.58 | **83.62** | 87.02 | +3.40 | [−1.16, +9.83] |
| 0 | 76.82 | **58.86** | 65.78 | +6.92 | [+1.79, +12.17] |
| +5 | 35.07 | **30.46** | 34.59 | +4.13 | [−0.12, +9.36] |

Twenty thousand bootstrap draws with speaker as the resampling unit: **both** noise-family observations for a speaker are drawn together. These intervals are **exploratory** and not multiplicity-adjusted. Differences at −5/+5 do not establish nonzero average population effects. At 0 dB, the interval excludes zero, supporting an observed disadvantage for light CF before DPDF on these conditions.

At +5 dB, the low-mask hybrid is 0.49 pp *better* than unfiltered WER, but the paired 95% interval for hybrid minus raw spans [−6.99, +5.79] pp; the previously proposed *2-percentage-point maximum WER deterioration* cannot be confirmed with adequate certainty. Therefore **no high-SNR automatic CF preset is justified** by these data.

## Noise attenuation and speech distortion measures

The metrics in `summary.csv` include (a) SI-SDR against the known clean target **after 12 seconds**, and (b) reduction in RMS during **0.75–1.9 s of noise-only preamble**. This is *quiet-region noise attenuation* rather than speech-present output SNR or MOS. For example, at +5 dB white noise, direct DPDF cap20 achieves mean noise-only attenuation **20.15 dB** and SI-SDR **13.81 dB**. Low-mask CF→DPDF cap20 achieves **25.02 dB** quiet-noise attenuation, but lower SI-SDR **10.18 dB**, and WER 31.31% instead of direct DPDF 30.58%. Strong CF→DPDF cap20 reaches **27.83 dB** attenuation but lowers SI-SDR to **8.13 dB** and worsens WER to 43.45%. More attenuation does not establish better intelligibility.

The reference-ASR error floor was measured separately from the same clean bandlimited passages: **19 errors / 412 words = 4.61% WER**. Thus high noisy WER is not explained merely by poor ASR recognition of clean speech.

## Interpretation and practical decision

1. Retain **CF 0/0/0 → DPDFNet-2** as primary baseline for further study and do **not** make CF a mandatory first stage.
2. CF 0/10/45 may be a user-selectable listening-comfort alternative but showed no consistent WER gain; one colored-noise condition provided compelling evidence of harm at 0 and +5 dB. Run blinded listening comparisons before inferring or rejecting watery artifacts.
3. The stronger CF 5/30/65 provided more quiet-noise attenuation but substantially worse WER at 0 and +5 dB; this setting should not be an automatic ASR-first default. The design does **not** isolate mask=30% from spectral=65% or the Wiener interaction, so it does not prove which element causes any perceived underwater sound.
4. No training, RNNoise evaluation, or live UI integration was performed. Model-normalization alpha and suppression-envelope timing were not newly tuned.
5. **Important unresolved requirement:** No verified *speech-free, real HF receiver noise* was available. Uploaded files titled `SSB Recordings.zip` contain conversations, and earlier use of an unchecked QSO fragment led to second-speaker contamination. I deliberately excluded all those recordings from the present WER benchmark. The colored Gaussian condition is **not** a substitute for verified recorded radio noise. Genuine on-air generalization remains untested here.
6. With only 12 voices, 412 unique reference words, and three anchor SNRs, these results can reject the assumption of an automatic CF advantage, but **cannot establish final production presets**. A stronger next gate would use a strictly verified speech-free, multiple-receiver background dataset plus more independent utterances and a pre-registered +5 dB WER non-inferiority margin.

## Reproducibility and source assets

- `run_confirmatory.py` generates the exact-noise mixtures and records all ASR hypotheses; `extract_speakers.py` extracts the predetermined chapters from the supplied `dev-clean.tar.gz` archive; `clean_asr.py` measures the clean recognizer floor.
- `audit.py` verifies exact SNR, additive mixing, signal levels, unique rows, hypothesis edit distances and model delays; tests pass.
- `analyze.py` calculates per-condition WER and speaker-cluster uncertainty; `analyze_pooled.py` resamples the two noise types together by speaker.
- `results/holdout_white.csv` and `results/holdout_white_B.csv` are worker output partitions. `results/holdout_colored_color.csv` and `results/holdout_colored_colorB.csv` are colored-noise partitions; any 6295 overlap is **byte-identical in errors and reference counts** and explicitly deduplicated by key. The canonical merged CSV is `results/all_results.csv` with one row per speaker, noise, SNR and path.
- `listening/index.html` and local lossless FLAC files allow switching at matched gain; first 2 s noise-only, 10 s speaker warm-up, target after 12 s.
- DPDF 8 kHz ONNX SHA-256: `6218f1dbd6e4bac5768c63b7d899fe7b84b3788f2a35c4e246d4ab0946165c5d`.
- Faster Whisper offline model.bin SHA-256: `2a166925539a16005f14ff328359f9b9adb9dc4fb631bb3b227526862e93e2ef`.
- All reference transcripts originate from LibriSpeech `dev-clean`, and every ASR hypothesis is retained. The models and FLAC corpora are distributed outside the Git repository consistent with its `.gitignore`.